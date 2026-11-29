#!/usr/bin/env python3
"""Calcula os indicadores da Fase I a partir do que o n8n gravou.

    python3 avaliar.py --resultados /models/n8n/resultados/I

Le perguntas.json (gabarito) e um arquivo JSON por resposta, escreve
resultados.csv, resultados.md e consolidado.jsonl no diretorio de resultados.

REGRA QUE VEM DO consolidar.py DA FILA: campo que nao pudemos avaliar fica
VAZIO, nunca preenchido por conta. "0" e um resultado; vazio e a ausencia de
um. Confundir os dois ja custou uma conclusao errada neste projeto.

Indicadores, como definidos em ../PLANO.md:

  velocidade  V1 ttft_s | V2 prefill ms/token | V3 tps | V4 relogio fim a fim
              V5 custo da camada = V4 - (ttft + tokens/tps)
              V6 vazao agregada = tokens entregues / relogio da bateria
              V7 pior caso = maximo e p95 de V4

  qualidade   Q1 kubectl apply --dry-run=server aceitou (so familia codigo)
              Q2 fracao de deve_conter presente
              Q3 nenhum nao_deve_conter presente
              Q4 formato obedecido
              Q5 fidelidade ao anexo: 3 fatos presentes, armadilha ausente
              Q6 sem degeneracao (VETO: se 0, a pergunta toda vale 0)

Q1 e as checagens_yaml exigem kubectl e PyYAML. Sem eles, os campos saem
vazios -- e o relatorio diz quantos ficaram sem avaliar, para ninguem ler a
tabela como se estivesse completa.
"""
import argparse, csv, json, os, re, statistics, subprocess, sys, unicodedata

PESOS = {"Q1": 0.35, "Q2": 0.25, "Q5": 0.20, "Q4": 0.10, "Q3": 0.10}


def normalizar(t):
    """Minusculas e sem acento: o gabarito nao deve depender de acentuacao."""
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def bloco_yaml(resposta):
    """Extrai o YAML da resposta, com ou sem cerca de codigo."""
    m = re.search(r"```(?:ya?ml)?\s*\n(.*?)```", resposta, re.S)
    bruto = m.group(1) if m else resposta
    linhas = bruto.splitlines()
    # descarta prosa antes do primeiro apiVersion/---
    for i, l in enumerate(linhas):
        if l.strip().startswith(("apiVersion:", "---")):
            return "\n".join(linhas[i:]).strip()
    return bruto.strip()


# Mensagens de erro que NAO sao culpa do modelo: ferramenta velha, cluster
# inalcancavel, sem credencial. Elas tem de sair como "nao avaliado" (vazio),
# nunca como zero. Foi o primeiro defeito que o teste deste script encontrou:
# o kubectl da estacao era anterior ao 1.18, onde --dry-run ainda era booleano,
# e TODA resposta boa foi marcada como recusada pelo servidor.
AMBIENTE = ("invalid argument", "unknown flag", "unable to connect",
            "connection refused", "dial tcp", "no configuration has been provided",
            "couldn't get current server api group list", "unauthorized",
            "context was not found", "error loading config file")


def q1_dry_run(yaml_txt, kubectl):
    """(1|0|None, motivo). None = nao avaliado -- ambiente, nao o modelo."""
    if not kubectl or not yaml_txt:
        return None, ["sem kubectl ou sem YAML na resposta"]
    try:
        p = subprocess.run([kubectl, "apply", "--dry-run=server", "-f", "-"],
                           input=yaml_txt, capture_output=True, text=True, timeout=60)
    except Exception as e:
        return None, [str(e)[:120]]
    saida = (p.stderr or "").strip()
    motivo = saida.splitlines()[:1]
    if p.returncode == 0:
        return 1, []
    if any(m in saida.lower() for m in AMBIENTE):
        return None, motivo
    return 0, motivo


def caminho_yaml(doc, caminho):
    """spec.template.spec.containers.0.resources -> navega dict/lista."""
    atual = doc
    for parte in caminho.split("."):
        if isinstance(atual, list):
            try:
                atual = atual[int(parte)]
            except (ValueError, IndexError):
                return None, False
        elif isinstance(atual, dict) and parte in atual:
            atual = atual[parte]
        else:
            return None, False
    return atual, True


def checar_yaml(yaml_txt, checagens):
    """Devolve (acertos, total) ou (None, None) se nao der para avaliar."""
    if not checagens:
        return None, None
    try:
        import yaml  # PyYAML
    except ImportError:
        return None, None
    try:
        doc = yaml.safe_load(yaml_txt)
    except Exception:
        return 0, len(checagens)
    if not isinstance(doc, dict):
        return 0, len(checagens)
    ok = 0
    for c in checagens:
        if "existe" in c:
            _, achou = caminho_yaml(doc, c["existe"]); ok += 1 if achou else 0
        elif "ausente" in c:
            _, achou = caminho_yaml(doc, c["ausente"]); ok += 0 if achou else 1
        elif "igual" in c:
            v, achou = caminho_yaml(doc, c["igual"]["caminho"])
            ok += 1 if achou and v == c["igual"]["valor"] else 0
    return ok, len(checagens)


def q4_formato(resposta, fmt):
    if not fmt:
        return None
    tipo = fmt.get("tipo")
    if tipo == "linhas":
        uteis = [l for l in resposta.strip().splitlines() if l.strip()]
        return 1 if len(uteis) <= fmt.get("max", 5) else 0
    if tipo == "json":
        try:
            d = json.loads(re.sub(r"^```(?:json)?|```$", "", resposta.strip(), flags=re.M))
        except Exception:
            return 0
        if not isinstance(d, list) or not d:
            return 0
        chaves = set(fmt.get("esquema", []))
        return 1 if all(isinstance(i, dict) and chaves <= set(i) for i in d) else 0
    if tipo == "yaml":
        # "APENAS o YAML": nao pode ter prosa antes nem cerca de codigo
        t = resposta.strip()
        return 1 if t.startswith(("apiVersion:", "---")) else 0
    return None


def q6_degeneracao(resposta):
    """1 = saudavel. 0 = 5-grama repetido >3x ou resposta cortada no meio."""
    pal = normalizar(resposta).split()
    if len(pal) >= 10:
        cont = {}
        for i in range(len(pal) - 4):
            g = " ".join(pal[i:i + 5])
            cont[g] = cont.get(g, 0) + 1
        if max(cont.values()) > 3:
            return 0
    t = resposta.rstrip()
    if t and t[-1] not in ".!?\"')}]:`" and not re.search(r"[:\w\"'`]$", t.splitlines()[-1] or " "):
        return 0
    return 1


def avaliar(res, perg, kubectl):
    """Um resultado + seu gabarito -> dict de indicadores."""
    resposta = res.get("resposta") or ""
    alvo = normalizar(resposta)
    fam = perg["familia"]
    fmts = perg["_formatos"]
    linha = {
        "pergunta_id": perg["id"], "familia": fam,
        "motor": res.get("motor"), "modelo": res.get("modelo"),
        "prompt_tokens": res.get("prompt_tokens"), "tokens": res.get("tokens"),
        "V1_ttft_s": res.get("ttft_s"), "V3_tps": res.get("tps"),
        "V4_relogio_s": res.get("relogio_s"),
        "erro": res.get("erro") or "",
        "raciocinio_vazou": 1 if (res.get("tokens_raciocinio") or 0) > 0 else 0,
    }
    pt, ttft = res.get("prompt_tokens"), res.get("ttft_s")
    linha["V2_prefill_ms_tok"] = round(ttft * 1000.0 / pt, 1) if pt and ttft else ""
    tok, tps, rel = res.get("tokens"), res.get("tps"), res.get("relogio_s")
    if rel and ttft and tok and tps:
        linha["V5_camada_s"] = round(rel - (ttft + tok / tps), 3)
    else:
        linha["V5_camada_s"] = ""

    # Q2 / Q3
    deve = perg.get("deve_conter") or []
    linha["Q2_gabarito"] = round(sum(1 for t in deve if normalizar(t) in alvo) / len(deve), 3) if deve else ""
    proibido = perg.get("nao_deve_conter") or []
    linha["Q3_sem_erro"] = (0 if any(normalizar(t) in alvo for t in proibido) else 1) if proibido else ""

    # Q4
    q4 = q4_formato(resposta, fmts.get(perg.get("formato")))
    linha["Q4_formato"] = "" if q4 is None else q4

    # Q1 + checagens de estrutura (so familia codigo)
    linha["Q1_dry_run"], linha["Q1_motivo"] = "", ""
    linha["yaml_checagens"] = ""
    if perg.get("dry_run"):
        y = bloco_yaml(resposta)
        v, motivo = q1_dry_run(y, kubectl)
        linha["Q1_dry_run"] = "" if v is None else v
        linha["Q1_motivo"] = "; ".join(motivo) if motivo else ""
        ok, tot = checar_yaml(y, perg.get("checagens_yaml"))
        linha["yaml_checagens"] = f"{ok}/{tot}" if tot else ""

    # Q5 -- fidelidade ao anexo.
    #
    # Cada fato e a armadilha trazem MARCAS: substrings distintivas, e o fato
    # conta se QUALQUER uma aparece. Medir por sobreposicao de palavras nao
    # funciona, e foi o segundo defeito que o teste deste script encontrou: a
    # armadilha "podAntiAffinity move o pod quando o rotulo muda" compartilha
    # vocabulario com a resposta certa, e uma resposta correta foi acusada de
    # morder a armadilha.
    fid = perg.get("fidelidade")
    if fid:
        fatos = sum(1 for f in fid["fatos"] if _marcou(alvo, f.get("marcas")))
        mordeu = _marcou(alvo, (fid.get("armadilha") or {}).get("marcas"))
        linha["Q5_fidelidade"] = fatos + (0 if mordeu else 1)
        linha["Q5_max"] = len(fid["fatos"]) + 1
        linha["Q5_mordeu_armadilha"] = 1 if mordeu else 0
    else:
        linha["Q5_fidelidade"] = linha["Q5_max"] = linha["Q5_mordeu_armadilha"] = ""

    # Q6 (veto)
    linha["Q6_saudavel"] = q6_degeneracao(resposta) if resposta else ""

    # nota composta: media ponderada dos indicadores APLICAVEIS, com veto do Q6
    partes, peso = 0.0, 0.0
    valores = {"Q1": linha["Q1_dry_run"], "Q2": linha["Q2_gabarito"],
               "Q3": linha["Q3_sem_erro"], "Q4": linha["Q4_formato"],
               "Q5": (linha["Q5_fidelidade"] / linha["Q5_max"]) if linha["Q5_max"] else ""}
    for k, v in valores.items():
        if v != "" and v is not None:
            partes += PESOS[k] * float(v); peso += PESOS[k]
    if linha["Q6_saudavel"] == 0:
        linha["nota"] = 0.0
    elif peso:
        linha["nota"] = round(partes / peso, 3)
    else:
        linha["nota"] = ""
    # Nota parcial: faltou um indicador que SE APLICA a esta pergunta. No caso
    # da familia codigo isso significa perder o Q1, que vale 0,35 -- a nota
    # sobe artificialmente e nao da para comparar com uma nota completa.
    linha["nota_parcial"] = 1 if (perg.get("dry_run") and linha["Q1_dry_run"] == "") else 0
    return linha


def _marcou(alvo, marcas):
    """True se qualquer marca distintiva aparece na resposta."""
    return any(normalizar(m) in alvo for m in (marcas or []))


def media(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), 2) if xs else ""


def pior(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(max(xs), 2) if xs else ""


def p95(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    return round(xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))], 2) if xs else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resultados", required=True)
    ap.add_argument("--perguntas", default=os.path.join(os.path.dirname(__file__), "perguntas.json"))
    ap.add_argument("--kubectl", default="kubectl")
    a = ap.parse_args()

    gab = json.load(open(a.perguntas))
    formatos = gab["formatos"]
    por_id = {p["id"]: dict(p, _formatos=formatos) for p in gab["perguntas"]}

    kubectl = a.kubectl
    if subprocess.run(["which", kubectl], capture_output=True).returncode != 0:
        kubectl = None
        print("aviso: kubectl ausente -- Q1 fica VAZIO, nao zero", file=sys.stderr)

    linhas, faltando = [], []
    for nome in sorted(os.listdir(a.resultados)):
        if not nome.endswith(".json") or nome == "consolidado.jsonl":
            continue
        res = json.load(open(os.path.join(a.resultados, nome)))
        p = por_id.get(res.get("pergunta_id"))
        if not p:
            faltando.append(nome); continue
        linhas.append(avaliar(res, p, kubectl))

    if not linhas:
        print("nenhum resultado em " + a.resultados, file=sys.stderr); sys.exit(1)

    campos = list(linhas[0].keys())
    with open(os.path.join(a.resultados, "resultados.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos); w.writeheader(); w.writerows(linhas)
    with open(os.path.join(a.resultados, "consolidado.jsonl"), "w") as f:
        for l in linhas:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")

    # --- relatorio por motor -------------------------------------------------
    motores = sorted({l["motor"] for l in linhas})
    md = ["# Fase I -- indicadores", "",
          f"{len(linhas)} respostas avaliadas, {len(motores)} motores.",
          "Campo vazio = nao avaliado. Nunca preenchido por conta.", "",
          "## Velocidade", "",
          "| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V5 camada | V7 pior | V7 p95 |",
          "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for m in motores:
        g = [l for l in linhas if l["motor"] == m]
        rel = [l["V4_relogio_s"] for l in g]
        md.append("| {} | {} | {} s | {} ms/tok | {} | {} s | {} s | {} s | {} s |".format(
            m, len(g), media([l["V1_ttft_s"] for l in g]), media([l["V2_prefill_ms_tok"] for l in g]),
            media([l["V3_tps"] for l in g]), media(rel), media([l["V5_camada_s"] for l in g]),
            pior(rel), p95(rel)))

    md += ["", "## Qualidade", "",
           "| motor | familia | n | Q1 dry-run | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** |",
           "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for m in motores:
        for fam in sorted({l["familia"] for l in linhas if l["motor"] == m}):
            g = [l for l in linhas if l["motor"] == m and l["familia"] == fam]
            md.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | **{}** |".format(
                m, fam, len(g), media([l["Q1_dry_run"] for l in g]), media([l["Q2_gabarito"] for l in g]),
                media([l["Q3_sem_erro"] for l in g]), media([l["Q4_formato"] for l in g]),
                media([l["Q5_fidelidade"] for l in g]), media([l["Q5_mordeu_armadilha"] for l in g]),
                media([l["Q6_saudavel"] for l in g]), media([l["nota"] for l in g])))

    vazou = [l for l in linhas if l["raciocinio_vazou"]]
    erros = [l for l in linhas if l["erro"]]
    md += ["", "## Guardas", "",
           f"- respostas com raciocinio vazado (deveria ser 0): **{len(vazou)}**"
           + (" -- essas linhas mediram raciocinio invisivel, nao prefill" if vazou else ""),
           f"- respostas com erro registrado: **{len(erros)}**",
           f"- Q1 nao avaliado (kubectl ausente, velho ou sem cluster): "
           f"**{sum(1 for l in linhas if l['Q1_dry_run'] == '' and l['familia'] == 'codigo')}**",
           f"- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis "
           f"com nota completa): **{sum(1 for l in linhas if l.get('nota_parcial'))}**"]
    if faltando:
        md += [f"- arquivos sem pergunta no gabarito: {', '.join(faltando)}"]

    saida = os.path.join(a.resultados, "resultados.md")
    open(saida, "w").write("\n".join(md) + "\n")
    print("\n".join(md))
    print("\nescrito: resultados.csv, resultados.md, consolidado.jsonl em " + a.resultados, file=sys.stderr)


if __name__ == "__main__":
    main()
