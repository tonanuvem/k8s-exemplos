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


def contem(alvo, termo):
    """Busca com BORDA quando o termo e curto ou numerico.

    Sem borda, procurar "12" acha "120" e procurar "60" acha "160" -- com
    resposta_exata numerica isso transforma erro em acerto e acerto em erro.
    Termos longos de prosa continuam por substring, que e o que se quer para
    "hypertext transfer protocol".
    """
    t = normalizar(termo)
    if len(t) <= 4 or re.fullmatch(r"[\d.,%]+", t):
        # A borda exclui continuacao de NUMERO, nao pontuacao de frase.
        #
        # A primeira versao desta funcao usava (?<![\w,.]) e (?![\w,.]), para
        # que "12" nao casasse em "120" nem em "12,5". Mas isso tambem
        # rejeitava o PONTO FINAL: o Qwen3-14B respondeu "12." no sin-01 e foi
        # reprovado, enquanto o Qwen3-4B respondeu "12" e passou -- mesma
        # resposta, veredictos opostos. Pego na Fase Q comparando as duas
        # respostas cruas.
        #
        # Agora o que bloqueia e separador SEGUIDO DE DIGITO:
        #   "12."    -> casa      (ponto final, nada depois)
        #   "12, e"  -> casa      (virgula de frase)
        #   "120"    -> nao casa  (digito continua)
        #   "12,5"   -> nao casa  (separador decimal)
        borda = (r"(?<!\w)(?<!\d[,.])" + re.escape(t) + r"(?!\w)(?![,.]\d)")
        return re.search(borda, alvo) is not None
    return t in alvo


def _so_alnum(v):
    return "".join(c for c in normalizar(str(v)) if c.isalnum())


def _bool_de(v):
    if isinstance(v, bool):
        return v
    t = normalizar(str(v)).strip()
    if t in ("true", "sim", "yes", "1", "verdadeiro"):
        return True
    if t in ("false", "nao", "no", "0", "falso"):
        return False
    return None


def _numero(v):
    """float se o valor for numerico em qualquer notacao comum, senao None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^\d,.\-]", "", str(v))
    if not re.search(r"\d", t):
        return None
    if "," in t and "." in t:       # 1.234,56
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:                  # 179,70
        t = t.replace(",", ".")
    try:
        return float(t)
    except Exception:
        return None


def valor_igual(esperado, atual):
    """Compara rotulo esperado com o que o modelo devolveu.

    - booleano compara como booleano ("true", "sim", True sao o mesmo);
    - NUMERO compara como numero. Sem isto o avaliador marcava erro do MODELO
      onde o erro era do comparador: o Qwen3-30B-A3B devolveu 179.7 onde o
      gabarito dizia "179,70", e a comparacao por alfanumericos lia "1797" e
      "17970" como diferentes. Foi pego olhando a resposta crua, nao a tabela;
      e a razao de o avaliador guardar a resposta inteira.
    - o resto compara so por alfanumericos, entao "R$ 179,70" bate com
      "179,70", e "e-mail" bate com "email".
    """
    if isinstance(esperado, bool):
        return _bool_de(atual) is esperado
    ne, na = _numero(esperado), _numero(atual)
    if ne is not None and na is not None:
        return abs(ne - na) < 1e-9
    e, a = _so_alnum(esperado), _so_alnum(atual)
    return bool(e) and (e == a or e in a)


def json_da_resposta(resposta):
    """Extrai o primeiro JSON da resposta, com ou sem cerca de codigo."""
    t = resposta.strip()
    m = re.search(r"```(?:json)?\s*\n(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    for abre, fecha in (("[", "]"), ("{", "}")):
        i, j = t.find(abre), t.rfind(fecha)
        if i >= 0 and j > i:
            try:
                return json.loads(t[i:j + 1])
            except Exception:
                pass
    return None


def q1_rotulos(resposta, esperados):
    """(acertos, total). Aceita array de itens com "id" ou objeto unico."""
    d = json_da_resposta(resposta)
    plano = all(not isinstance(v, dict) for v in esperados.values())
    total = len(esperados) if plano else sum(len(v) for v in esperados.values())
    if d is None:
        return 0, total
    if plano:
        if not isinstance(d, dict):
            return 0, total
        return sum(1 for k, v in esperados.items() if valor_igual(v, d.get(k))), total
    # por id: aceita lista de objetos ou dict de dicts
    porid = {}
    if isinstance(d, list):
        for item in d:
            if isinstance(item, dict):
                porid[_so_alnum(item.get("id", ""))] = item
    elif isinstance(d, dict):
        porid = {_so_alnum(k): v for k, v in d.items() if isinstance(v, dict)}
    ok = 0
    for ident, campos in esperados.items():
        item = porid.get(_so_alnum(ident)) or {}
        ok += sum(1 for k, v in campos.items() if valor_igual(v, item.get(k)))
    return ok, total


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
    if tipo == "json_objeto":
        d = json_da_resposta(resposta)
        if not isinstance(d, dict):
            return 0
        return 1 if set(fmt.get("esquema", [])) <= set(d) else 0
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
    fam = perg.get("familia", "")
    fmts = perg["_formatos"]
    linha = {
        "pergunta_id": perg["id"], "rota": perg.get("rota", ""), "familia": fam,
        "motor": res.get("motor"), "modelo": res.get("modelo"),
        "prompt_tokens": res.get("prompt_tokens"), "tokens": res.get("tokens"),
        "V1_ttft_s": res.get("ttft_s"), "V3_tps": res.get("tps"),
        "V4_relogio_s": res.get("relogio_s"),
        "erro": res.get("erro") or "",
        # RACIOCINIO: indicador, nao guarda.
        #
        # Ate 30/11 este campo era so "vazou?", 1 se houvesse qualquer token de
        # raciocinio. Fazia sentido quando todo motor era Qwen3 com
        # enable_thinking=False. A Fase O derrubou: no gpt-oss-120b, 281 dos
        # 336 tokens gerados num item eram raciocinio -- 74%, e o /no_think nao
        # o impede porque e convencao do Qwen. Nao e anomalia a zerar: e a
        # maior parte do custo de geracao daquele motor.
        #
        # Entao agora sao dois campos com papeis diferentes:
        #   tokens_raciocinio  quanto foi gerado e descartado  (INDICADOR)
        #   raciocinio_vazou   o raciocinio apareceu na RESPOSTA  (guarda)
        #
        # A guarda continua existindo e continua tendo de ser zero, mas agora
        # mede a coisa certa: contaminacao do texto visivel, nao a existencia
        # de raciocinio. Detectada pelos marcadores que os modelos usam.
        "tokens_raciocinio": res.get("tokens_raciocinio"),
        "raciocinio_vazou": 1 if any(
            marca in alvo for marca in ("<think>", "</think>", "<|channel|>",
                                        "analysis<|message|>")) else 0,
    }
    # V9 -- a fatia da geracao que foi raciocinio invisivel. Vazio quando o
    # motor nao raciocina (Qwen3 com thinking desligado da 0, nao vazio).
    #
    # ZERO MEDIDO x ZERO POR INSTRUMENTO QUEBRADO -- a distincao importa.
    #
    # Ate 30/11 o LangGraph DESCARTAVA o reasoning_content (o langchain-openai
    # nao o mapeava), entao todo registro antigo traz tokens_raciocinio=0. Na
    # Fase O isso e FALSO: o motor gerou 116 tokens de raciocinio no pag-01 e
    # o registro diz 0. Publicar "0,0%" ali seria preencher por conta, que e
    # exatamente o que a regra deste projeto proibe.
    #
    # O marcador de que a captura existia e o prompt_tokens: ele e o raciocinio
    # chegaram na MESMA correcao do LangGraph (a troca do cliente HTTP), e
    # antes dela o prompt_tokens vinha nulo em toda fase. Nao serve o
    # completion_tokens, que so entrou no registro do bateria.sh DEPOIS, ja
    # na Fase Q -- usa-lo deixaria a Fase O-b vazia tendo ela medido 27%.
    #
    # Consequencia, e ela e correta: nas fases anteriores a correcao o V9 fica
    # vazio TAMBEM nos motores Qwen, onde o raciocinio estava desligado. Que
    # ele seria zero ali e inferencia nossa, nao medicao -- e inferencia nao
    # entra em celula de tabela neste projeto.
    _rac, _vis = res.get("tokens_raciocinio"), res.get("tokens")
    _capturava = res.get("prompt_tokens") is not None
    if (_capturava and isinstance(_rac, (int, float))
            and isinstance(_vis, (int, float)) and (_rac + _vis)):
        linha["V9_raciocinio_pct"] = round(100.0 * _rac / (_rac + _vis), 1)
    else:
        linha["V9_raciocinio_pct"] = ""
    pt, ttft = res.get("prompt_tokens"), res.get("ttft_s")
    linha["V2_prefill_ms_tok"] = round(ttft * 1000.0 / pt, 1) if pt and ttft else ""
    tok, tps, rel = res.get("tokens"), res.get("tps"), res.get("relogio_s")
    if rel and ttft and tok and tps:
        linha["V5_camada_s"] = round(rel - (ttft + tok / tps), 3)
    else:
        linha["V5_camada_s"] = ""

    # Q2 -- cobertura do gabarito. Duas formas: "deve_conter" exige TODOS
    # (fracao presente) e "deve_conter_algum" exige QUALQUER UM (0 ou 1), que
    # e o que serve para "a resposta certa e dizer que nao sabe", onde ha
    # muitas maneiras validas de dizer a mesma coisa.
    deve = perg.get("deve_conter") or []
    algum = perg.get("deve_conter_algum") or []
    if deve and algum:
        parte = sum(1 for t in deve if contem(alvo, t)) / len(deve)
        linha["Q2_gabarito"] = round((parte + (1 if any(contem(alvo, t) for t in algum) else 0)) / 2, 3)
    elif deve:
        linha["Q2_gabarito"] = round(sum(1 for t in deve if contem(alvo, t)) / len(deve), 3)
    elif algum:
        linha["Q2_gabarito"] = 1 if any(contem(alvo, t) for t in algum) else 0
    else:
        linha["Q2_gabarito"] = ""
    proibido = perg.get("nao_deve_conter") or []
    linha["Q3_sem_erro"] = (0 if any(contem(alvo, t) for t in proibido) else 1) if proibido else ""

    # Q4
    q4 = q4_formato(resposta, fmts.get(perg.get("formato")))
    linha["Q4_formato"] = "" if q4 is None else q4

    # Q1 -- acerto objetivo. Tres mecanismos, por ordem de precisao, e so um
    # se aplica a cada pergunta:
    #
    #   resposta_exata     valor unico, com borda ("12" nao casa em "120")
    #   rotulos_esperados  classificacao/extracao em JSON contra gabarito
    #   dry_run            kubectl apply --dry-run=server (familia codigo)
    #
    # A versao 1 deste arquivo tinha so o dry_run, porque as familias eram de
    # assunto. Com as rotas de produto, o acerto objetivo passou a ser rotulo
    # e valor -- que e MAIS exato que o dry-run, porque triagem tem gabarito.
    linha["Q1_objetivo"], linha["Q1_mecanismo"], linha["Q1_motivo"] = "", "", ""
    linha["Q1_detalhe"], linha["yaml_checagens"] = "", ""
    if perg.get("resposta_exata"):
        linha["Q1_mecanismo"] = "resposta_exata"
        linha["Q1_objetivo"] = 1 if any(contem(alvo, t) for t in perg["resposta_exata"]) else 0
    elif perg.get("rotulos_esperados"):
        linha["Q1_mecanismo"] = "rotulos"
        ok, tot = q1_rotulos(resposta, perg["rotulos_esperados"])
        linha["Q1_objetivo"] = 1 if tot and ok == tot else 0
        linha["Q1_detalhe"] = f"{ok}/{tot}"
    elif perg.get("dry_run"):
        linha["Q1_mecanismo"] = "dry_run"
        y = bloco_yaml(resposta)
        v, motivo = q1_dry_run(y, kubectl)
        linha["Q1_objetivo"] = "" if v is None else v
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
    valores = {"Q1": linha["Q1_objetivo"], "Q2": linha["Q2_gabarito"],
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
    linha["nota_parcial"] = 1 if (linha["Q1_mecanismo"] and linha["Q1_objetivo"] == "") else 0

    cpass, ctot, cfalhas = avaliar_criterios(resposta, alvo, perg)
    linha["criterios_ok"] = cpass
    linha["criterios_total"] = ctot
    linha["nota_criterios"] = round(cpass / ctot, 3) if ctot else ""
    linha["criterios_falhos"] = " / ".join(cfalhas)
    return linha


def avaliar_criterios(resposta, alvo, perg):
    """(passou, total, falhas) sobre os criterios da pergunta.

    POR QUE ISTO EXISTE, ao lado da nota e nao no lugar dela.
    Com 5 perguntas por rota, UMA resposta valia ~20 pontos na nota: 0,82
    contra 0,84 era empate e o aluno lia como ranking. Com 36 criterios
    distribuidos nas 10 perguntas, um criterio vale ~5,5 pontos.

    A nota antiga NAO muda. Mudar o gabarito muda a ESCALA das notas
    historicas, o que e diferente de consertar um comparador: um conserto
    corrige um veredicto errado, granularidade nova redefine a regua. Entao
    nota_criterios entra ao lado, e publicar as duas em paralelo mede se
    granularidade muda alguma conclusao ou so muda os numeros.

    Cada criterio reaproveita um mecanismo que ja existe -- contem() com
    borda, q1_rotulos() para rotulo, _marcou() para fato -- e nenhum deles
    chama LLM nenhum: continuam deterministicos e conferiveis a mao.
    """
    criterios = perg.get("criterios") or []
    if not criterios:
        return "", "", []
    passou, falhas = 0, []
    linhas_resp = [l for l in resposta.splitlines() if l.strip()]
    for c in criterios:
        if "exata" in c or "contem_algum" in c:
            ok = any(contem(alvo, t) for t in (c.get("exata") or c.get("contem_algum")))
        elif "nao_contem" in c:
            ok = not any(contem(alvo, t) for t in c["nao_contem"])
        elif "fato" in c:
            ok = _marcou(alvo, c["fato"])
        elif "max_linhas" in c:
            ok = len(linhas_resp) <= c["max_linhas"]
        elif "max_palavras" in c:
            ok = len(resposta.split()) <= c["max_palavras"]
        elif "rotulo" in c:
            r = c["rotulo"]
            esperado = ({r["id"]: {r["campo"]: r["valor"]}} if "id" in r
                        else {r["campo"]: r["valor"]})
            acertos, total = q1_rotulos(resposta, esperado)
            ok = acertos == total and total > 0
        else:
            # Criterio sem mecanismo nao e avaliado por conta: e defeito do
            # gabarito, e tem de aparecer como tal.
            falhas.append("SEM MECANISMO: " + c.get("diz", "?"))
            continue
        if ok:
            passou += 1
        else:
            falhas.append(c.get("diz", "?"))
    return passou, len(criterios), falhas


def _marcou(alvo, marcas):
    """True se qualquer marca distintiva aparece na resposta."""
    return any(normalizar(m) in alvo for m in (marcas or []))


def media(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(statistics.mean(xs), 2) if xs else ""


def pior(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(max(xs), 2) if xs else ""


def faixa(xs):
    """min-mediana-max, para publicar DISTRIBUICAO ao lado da media.

    Com n=5 um histograma seria teatro, mas a media ja escondeu duas coisas
    num unico dia: o tps do 1,7B caiu de 5,66 para 4,52 por causa de UMA
    resposta de 1 token, e o TTFT do 4B "saiu do SLA" por causa do PRIMEIRO
    item, que pagava a paginacao do EBS. Nos dois casos a media escondeu e a
    inspecao item a item revelou. Tres numeros a mais por linha resolvem.
    """
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    if not xs:
        return ""
    return "%g / %g / %g" % (round(xs[0], 2), round(statistics.median(xs), 2),
                             round(xs[-1], 2))


def p95(xs):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    return round(xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))], 2) if xs else ""


def _comparar(linhas, pasta):
    """Tabela da corrida atual contra uma medicao de referencia.

    O que se compara e o que SOBREVIVE a troca de instrumento: relogio por
    item e acerto objetivo. Nao se compara ttft nem tps entre corridas de
    instrumentos diferentes -- foi exatamente isso que tornou o TTFT da Fase O
    incomparavel com o da Fase O-b.

    Diferenca de relogio abaixo de 15% nao e marcada: o lab varia sozinho (o
    primeiro item de cada corrida paga a paginacao do EBS, e o reuso de
    prefixo depende da ordem).

    E ha um PISO ABSOLUTO de 2 s, alem dos 15%. O relogio e gravado em
    segundos inteiros, entao duas corridas identicas podem diferir em 1 s por
    arredondamento de cada lado -- 2 s no total. Num item de 4 s isso da 50%,
    e o limiar percentual sozinho marcava **+50%** onde nao havia diferenca
    nenhuma: so a resolucao do instrumento. Os itens sincronos da bateria
    gastam 3 a 7 s, ou seja, a maioria caia nessa faixa. Para ser marcada,
    a diferenca tem de passar dos 15% E dos 2 s.
    """
    ref_csv = os.path.join(pasta, "resultados.csv")
    if not os.path.exists(ref_csv):
        return ["", "## Contra a referencia", "",
                f"_nao encontrei `resultados.csv` em `{pasta}`._"]
    with open(ref_csv, encoding="utf-8") as f:
        ref = list(csv.DictReader(f))

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    md = ["", "## Contra a medicao de referencia", "",
          f"Referencia: `{pasta}`. Compara o que sobrevive a troca de",
          "instrumento -- **relogio por item** e **acerto objetivo**. Diferenca",
          "de relogio abaixo de 15% **ou** de 2 s conta como igual: o lab varia",
          "sozinho, e 2 s e a resolucao do relogio (gravado em segundos).", "",
          "| pergunta | motor | relogio ref | relogio agora | | Q1 ref | Q1 agora | |",
          "| :--- | :--- | ---: | ---: | :--- | :---: | :---: | :--- |"]
    idx = {(r["pergunta_id"], r["motor"]): r for r in ref}
    iguais = difer = 0
    for l in sorted(linhas, key=lambda x: (x["motor"], x["pergunta_id"])):
        r = idx.get((l["pergunta_id"], l["motor"]))
        if not r:
            continue
        ra, rb = num(r.get("V4_relogio_s")), num(l.get("V4_relogio_s"))
        if ra and rb:
            d = (rb - ra) / ra * 100.0
            # Os dois criterios juntos: 15% E 2 s. Ver a docstring.
            if abs(d) < 15 or abs(rb - ra) < 2:
                marca = "igual"
            else:
                marca = "**%+.0f%%**" % d
        else:
            marca = ""
        qa, qb = r.get("Q1_objetivo", ""), l.get("Q1_objetivo", "")
        if qa == "" and qb == "":
            qm = ""
        elif str(qa) == str(qb):
            qm = "igual"; iguais += 1
        else:
            qm = "**MUDOU**"; difer += 1
        md.append("| {} | {} | {} s | {} s | {} | {} | {} | {} |".format(
            l["pergunta_id"], l["motor"],
            r.get("V4_relogio_s", ""), l.get("V4_relogio_s", ""), marca,
            qa if qa != "" else "-", qb if qb != "" else "-", qm))
    md += ["", f"Acerto objetivo: **{iguais} igual(is)**, **{difer} diferente(s)**.", ""]
    if difer:
        md += ["Acerto que muda entre duas corridas do MESMO motor com",
               "`temperature=0` nao e ruido: ou o motor nao e deterministico",
               "como se supoe, ou alguma coisa do ambiente mudou. Vale olhar a",
               "resposta crua antes de concluir qualquer coisa.", ""]
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resultados", required=True)
    ap.add_argument("--perguntas", default=os.path.join(os.path.dirname(__file__), "perguntas.json"))
    ap.add_argument("--kubectl", default="kubectl")
    # --referencia: a medicao de referencia com que comparar. O aluno RODA a
    # bateria e compara com o que ja foi medido, entao o avaliador tem de
    # saber fazer essa conta -- senao a comparacao vira "olhar duas tabelas
    # lado a lado", que e onde o erro de leitura mora.
    ap.add_argument("--referencia", default=None,
                    help="pasta de uma medicao anterior, para comparar")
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
        # "._nome.json" e lixo de AppleDouble: o tar do macOS cria um desses
        # por arquivo, o glob do shell os pula (comecam com ponto) e o
        # os.listdir NAO -- o sintoma e um UnicodeDecodeError num arquivo que
        # pelo ls nem existe.
        if nome.startswith("._") or not nome.endswith(".json"):
            continue
        if nome in ("consolidado.jsonl", "bateria.json"):
            continue
        # encoding explicito: sem ele o Python usa o do locale da maquina, e
        # um master com locale C leria como ASCII.
        with open(os.path.join(a.resultados, nome), encoding="utf-8") as fh:
            res = json.load(fh)
        p = por_id.get(res.get("pergunta_id"))
        if not p:
            faltando.append(nome); continue
        linhas.append(avaliar(res, p, kubectl))

    if not linhas:
        print("nenhum resultado em " + a.resultados, file=sys.stderr); sys.exit(1)

    campos = list(linhas[0].keys())
    with open(os.path.join(a.resultados, "resultados.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos); w.writeheader(); w.writerows(linhas)
    with open(os.path.join(a.resultados, "consolidado.jsonl"), "w", encoding="utf-8") as f:
        for l in linhas:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")

    # --- relatorio, por motor e por ROTA ------------------------------------
    #
    # A rota manda no indicador. Na sincrona o usuario espera, entao TTFT e
    # pior caso decidem. Na assincrona ninguem espera: TTFT nao e indicador
    # nenhum, e o que decide e quantos itens por hora e se a fila drena.
    motores = sorted({l["motor"] for l in linhas})
    rotas = [r for r in ("sincrona", "assincrona") if any(l["rota"] == r for l in linhas)]
    md = ["# Fase I -- indicadores", "",
          f"{len(linhas)} respostas avaliadas, {len(motores)} motores, "
          f"{len(rotas)} rota(s).",
          "Campo vazio = nao avaliado. Nunca preenchido por conta.", ""]

    if "sincrona" in rotas:
        md += ["## Rota sincrona (chatbot) -- o usuario espera", "",
               "SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.", "",
               "| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | "
               "V4 min/med/max | V7 p95 | V9 raciocinio | SLA |",
               "| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |"]
        for m in motores:
            g = [l for l in linhas if l["motor"] == m and l["rota"] == "sincrona"]
            if not g:
                continue
            rel = [l["V4_relogio_s"] for l in g]
            ttft, pp = media([l["V1_ttft_s"] for l in g]), p95(rel)
            ok = ("ok" if (isinstance(ttft, (int, float)) and ttft <= 5
                           and isinstance(pp, (int, float)) and pp <= 30) else "fora")
            rac = media([l["V9_raciocinio_pct"] for l in g])
            md.append("| {} | {} | {} s | {} ms/tok | {} | {} s | {} | {} s | {} | {} |".format(
                m, len(g), ttft, media([l["V2_prefill_ms_tok"] for l in g]),
                media([l["V3_tps"] for l in g]), media(rel), faixa(rel), pp,
                (str(rac) + "%") if rac != "" else "", ok))

    if "assincrona" in rotas:
        md += ["", "## Rota assincrona (triagem) -- ninguem espera", "",
               "TTFT nao entra: medir o primeiro token numa rota em que a resposta",
               "chega depois e medir o que nao importa. O que decide e vazao.", "",
               "| motor | n | V4 relogio por item | **itens/hora** | "
               "V4 min/med/max | V5 camada | V9 raciocinio |",
               "| :--- | ---: | ---: | ---: | :---: | ---: | ---: |"]
        for m in motores:
            g = [l for l in linhas if l["motor"] == m and l["rota"] == "assincrona"]
            if not g:
                continue
            rel = [l["V4_relogio_s"] for l in g]
            mrel = media(rel)
            iph = round(3600.0 / mrel, 1) if isinstance(mrel, (int, float)) and mrel else ""
            rac = media([l["V9_raciocinio_pct"] for l in g])
            md.append("| {} | {} | {} s | **{}** | {} | {} s | {} |".format(
                m, len(g), mrel, iph, faixa(rel),
                media([l["V5_camada_s"] for l in g]),
                (str(rac) + "%") if rac != "" else ""))

    md += ["", "## Qualidade", "",
           "| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |",
           "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for m in motores:
        for r in rotas:
            g = [l for l in linhas if l["motor"] == m and l["rota"] == r]
            if not g:
                continue
            md.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | **{}** | **{}** |".format(
                m, r, len(g), media([l["Q1_objetivo"] for l in g]), media([l["Q2_gabarito"] for l in g]),
                media([l["Q3_sem_erro"] for l in g]), media([l["Q4_formato"] for l in g]),
                media([l["Q5_fidelidade"] for l in g]), media([l["Q5_mordeu_armadilha"] for l in g]),
                media([l["Q6_saudavel"] for l in g]), media([l["nota"] for l in g]),
                media([l["nota_criterios"] for l in g])))

    md += ["", "### Pergunta por pergunta (Q1 objetivo)", "",
           "| pergunta | mecanismo | " + " | ".join(motores) + " |",
           "| :--- | :--- | " + " | ".join("---:" for _ in motores) + " |"]
    for pid in sorted({l["pergunta_id"] for l in linhas}):
        g = {l["motor"]: l for l in linhas if l["pergunta_id"] == pid}
        mec = next((l["Q1_mecanismo"] for l in g.values() if l["Q1_mecanismo"]), "")
        cels = []
        for m in motores:
            l = g.get(m)
            if not l:
                cels.append("")
            elif not l["Q1_mecanismo"]:
                cels.append("sem Q1")
            elif l["Q1_objetivo"] == "":
                cels.append("nao avaliado")
            else:
                cels.append(("acertou" if l["Q1_objetivo"] == 1 else "errou")
                            + (f" {l['Q1_detalhe']}" if l["Q1_detalhe"] else ""))
        md.append(f"| {pid} | {mec} | " + " | ".join(cels) + " |")
    md += ["", "Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria",
           "detecta diferenca grande e NAO ordena modelos proximos. Diferenca de",
           "uma pergunta le-se como empate.", ""]

    vazou = [l for l in linhas if l["raciocinio_vazou"]]
    erros = [l for l in linhas if l["erro"]]
    md += ["", "## Guardas", "",
           f"- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): "
           f"**{len(vazou)}**"
           + (" -- marcador de raciocinio apareceu na resposta visivel" if vazou else ""),
           f"- respostas com erro registrado: **{len(erros)}**",
           f"- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): "
           f"**{sum(1 for l in linhas if l['Q1_mecanismo'] and l['Q1_objetivo'] == '')}**",
           f"- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis "
           f"com nota completa): **{sum(1 for l in linhas if l.get('nota_parcial'))}**"]
    if faltando:
        md += [f"- arquivos sem pergunta no gabarito: {', '.join(faltando)}"]

    if a.referencia:
        md += _comparar(linhas, a.referencia)

    saida = os.path.join(a.resultados, "resultados.md")
    open(saida, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    print("\nescrito: resultados.csv, resultados.md, consolidado.jsonl em " + a.resultados, file=sys.stderr)


if __name__ == "__main__":
    main()
