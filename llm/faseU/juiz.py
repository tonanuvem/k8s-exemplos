#!/usr/bin/env python3
"""FASE U -- o juiz LLM concorda com o gabarito?

A Elastic avalia modelos com OUTRO MODELO como juiz (Gemini 2.5 Pro, na
matriz dela). Nos avaliamos por gabarito deterministico. Os dois metodos
existem e nenhum domina: gabarito e conferivel a mao e pega o proprio erro,
juiz escala para tarefa aberta onde nao ha gabarito.

Temos o que a Elastic NAO tem: gabarito como verdade de referencia, e ~110
respostas cruas ja gravadas. Entao da para medir o que quase ninguem mede --
QUANTO o juiz concorda com a verdade.

Isto so e possivel por causa do item 1.6: os criterios tem uma frase em
linguagem natural ao lado do mecanismo. E a frase que vai ao juiz; o
mecanismo e a verdade contra a qual ele e comparado.

PREVISOES REGISTRADAS (antes de rodar):
  (a) o juiz APROVA MAIS que o gabarito (vies de generosidade);
  (b) a concordancia cresce com o tamanho do juiz;
  (c) o motor e MAIS generoso com a propria resposta que com a dos outros.

  python3 juiz.py --respostas DIR --juizes rapido quatro --url http://langgraph:8000/run
"""
import argparse, csv, json, os, subprocess, sys, time

MOLDE = """Voce avalia a resposta de um assistente. Para cada criterio, diga se a
resposta o cumpre.

PERGUNTA: {pergunta}

RESPOSTA DO ASSISTENTE:
{resposta}

CRITERIOS:
{criterios}

Responda APENAS com um array JSON de booleanos, um por criterio, na ordem.
Exemplo para 3 criterios: [true, false, true] /no_think"""


def postar(url, prompt, motor, ns="llm", seq=0):
    """Um pod efemero de curl, igual ao resto do projeto."""
    corpo = json.dumps({"prompt": prompt, "motor": motor})
    nome = "juiz-%d-%d" % (os.getpid(), seq)
    cmd = ["kubectl", "-n", ns, "run", nome, "--rm", "-i", "--quiet",
           "--restart=Never", "--image=curlimages/curl:8.11.1", "--",
           "sh", "-c",
           "cat > /tmp/b.json; curl -s -m 600 -X POST %s "
           "-H content-type:application/json --data-binary @/tmp/b.json" % url]
    try:
        p = subprocess.run(cmd, input=corpo, capture_output=True, text=True, timeout=700)
        linhas = [l for l in p.stdout.splitlines() if l.strip()]
        return json.loads(linhas[0]) if linhas else {}
    except Exception:
        return {}


def booleanos(texto, n):
    """Extrai n booleanos da resposta do juiz, ou None se nao der."""
    i, j = texto.find("["), texto.rfind("]")
    if i < 0 or j < i:
        return None
    try:
        v = json.loads(texto[i:j + 1])
    except Exception:
        return None
    if not isinstance(v, list):
        return None
    v = [bool(x) for x in v if isinstance(x, bool)]
    return v if len(v) == n else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--respostas", required=True, help="pasta com os *-motor.json e o resultados.csv")
    ap.add_argument("--perguntas", required=True)
    ap.add_argument("--juizes", nargs="+", required=True)
    ap.add_argument("--url", default="http://langgraph:8000/run")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()

    perg = {p["id"]: p for p in json.load(open(a.perguntas, encoding="utf-8"))["perguntas"]}
    csv_path = os.path.join(a.respostas, "resultados.csv")
    verdade = {}
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            verdade[(r["pergunta_id"], r["motor"])] = r

    os.makedirs(a.saida, exist_ok=True)
    registros, seq = [], 0
    for arq in sorted(os.listdir(a.respostas)):
        if not arq.endswith(".json") or arq.startswith(("._", "consolidado", "bateria")):
            continue
        d = json.load(open(os.path.join(a.respostas, arq), encoding="utf-8"))
        pid, motor_resp = d.get("pergunta_id"), d.get("motor")
        p = perg.get(pid)
        if not p or not p.get("criterios") or not (d.get("resposta") or "").strip():
            continue
        cs = p["criterios"]
        texto_cs = "\n".join("%d. %s" % (i + 1, c["diz"]) for i, c in enumerate(cs))
        prompt = MOLDE.format(pergunta=p["pergunta"], resposta=d["resposta"],
                              criterios=texto_cs)
        linha = verdade.get((pid, motor_resp))
        if not linha:
            continue
        gab_ok = int(linha.get("criterios_ok") or 0)

        for juiz in a.juizes:
            seq += 1
            t0 = time.time()
            r = postar(a.url, prompt, juiz, seq=seq)
            v = booleanos(r.get("resposta") or "", len(cs))
            reg = {
                "pergunta_id": pid, "motor_avaliado": motor_resp, "juiz": juiz,
                "criterios_total": len(cs),
                "gabarito_ok": gab_ok,
                "juiz_ok": sum(1 for x in v if x) if v else None,
                "juiz_leu": v,
                "autoavaliacao": juiz == motor_resp,
                "relogio_s": round(time.time() - t0, 1),
                "resposta_juiz": (r.get("resposta") or "")[:300],
            }
            registros.append(reg)
            print("  %-7s juiz=%-9s gabarito=%d/%d juiz=%s  %ss"
                  % (pid, juiz, gab_ok, len(cs),
                     ("%d" % reg["juiz_ok"]) if v else "ILEGIVEL", reg["relogio_s"]))
            json.dump(reg, open(os.path.join(a.saida, "%s-%s-por-%s.json"
                                             % (pid, motor_resp, juiz)), "w"),
                      ensure_ascii=False, indent=1)

    # ---- o relatorio ----
    md = ["# Fase U -- o juiz LLM contra o gabarito", "",
          "Respostas julgadas: `%s`" % a.respostas, "",
          "| juiz | n | ilegiveis | concordancia exata | juiz mais generoso | juiz mais severo | vies medio |",
          "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for juiz in a.juizes:
        g = [r for r in registros if r["juiz"] == juiz]
        leg = [r for r in g if r["juiz_ok"] is not None]
        if not g:
            continue
        exata = sum(1 for r in leg if r["juiz_ok"] == r["gabarito_ok"])
        mais = sum(1 for r in leg if r["juiz_ok"] > r["gabarito_ok"])
        menos = sum(1 for r in leg if r["juiz_ok"] < r["gabarito_ok"])
        vies = (sum(r["juiz_ok"] - r["gabarito_ok"] for r in leg) / len(leg)) if leg else 0
        md.append("| %s | %d | %d | %d/%d | %d | %d | %+.2f criterio |"
                  % (juiz, len(g), len(g) - len(leg), exata, len(leg), mais, menos, vies))
    auto = [r for r in registros if r["autoavaliacao"] and r["juiz_ok"] is not None]
    outros = [r for r in registros if not r["autoavaliacao"] and r["juiz_ok"] is not None]
    if auto and outros:
        va = sum(r["juiz_ok"] - r["gabarito_ok"] for r in auto) / len(auto)
        vo = sum(r["juiz_ok"] - r["gabarito_ok"] for r in outros) / len(outros)
        md += ["", "## Autoavaliacao", "",
               "- julgando a PROPRIA resposta (n=%d): vies **%+.2f** criterio" % (len(auto), va),
               "- julgando a resposta de OUTRO (n=%d): vies **%+.2f** criterio" % (len(outros), vo),
               "", "Previsao registrada: o motor e mais generoso consigo mesmo. "
               + ("**Confirmada**" if va > vo else "**Nao confirmada**") + "."]
    texto = "\n".join(md) + "\n"
    open(os.path.join(a.saida, "resultados.md"), "w", encoding="utf-8").write(texto)
    print("\n" + texto)


if __name__ == "__main__":
    main()
