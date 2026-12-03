#!/usr/bin/env python3
"""FASE M -- custo por item e por 1M tokens, calculado das medicoes.

METADE DESTA FASE NAO PRECISA DE PRECO, e essa metade e a que vale mais.
Custo e proporcional a NOS x RELOGIO, e como todas as instancias sao
r5.large a razao entre motores sai direto das medicoes -- imune a erro de
preco, a mudanca de tabela e a troca de regiao.

A outra metade precisa do preco, que vem de precos.json com a data da
consulta. Script e nao numero solto de proposito: se o preco mudar, a
tabela se refaz; numero escrito a mao num README envelhece em silencio.

  python3 custo.py                    # usa as medicoes de 30/11
  python3 custo.py --medicoes DIR ... # outras
"""
import argparse, csv, json, os, statistics

AQUI = os.path.dirname(os.path.abspath(__file__))
# nos ocupados por motor -- a topologia, nao o numero de pods
NOS = {"rapido": 1, "quatro": 1, "quatorze": 1, "vinte": 1, "esperto": 4, "teto": 6}
PADRAO = ["../faseI/medicoes/2026-11-30-4b", "../faseQ/medicoes/2026-11-30",
          "../faseO/medicoes/2026-11-30-low"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--medicoes", nargs="*", default=PADRAO)
    ap.add_argument("--precos", default=os.path.join(AQUI, "precos.json"))
    a = ap.parse_args()
    pr = json.load(open(a.precos, encoding="utf-8"))
    hora = pr["por_hora"]["r5.large"]

    linhas = []
    for d in a.medicoes:
        caminho = os.path.join(AQUI, d, "resultados.csv")
        if not os.path.exists(caminho):
            print("ausente: " + caminho)
            continue
        with open(caminho, encoding="utf-8") as f:
            linhas += [r for r in csv.DictReader(f) if r["rota"] == "assincrona"]

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    por_motor = {}
    for r in linhas:
        m = r["motor"]
        rel, tps = num(r["V4_relogio_s"]), num(r["V3_tps"])
        if rel:
            por_motor.setdefault(m, {"rel": [], "tps": []})["rel"].append(rel)
        if tps:
            por_motor.setdefault(m, {"rel": [], "tps": []})["tps"].append(tps)

    base = None
    saida = []
    for m, v in sorted(por_motor.items(), key=lambda kv: NOS.get(kv[0], 1) * statistics.mean(kv[1]["rel"])):
        nos = NOS.get(m)
        if not nos or not v["rel"]:
            continue
        rel = statistics.mean(v["rel"])
        nos_seg = nos * rel                    # a unidade imune a preco
        if base is None:
            base = nos_seg
        custo_item = nos * hora * rel / 3600.0
        tps = statistics.mean(v["tps"]) if v["tps"] else None
        por_1m = (nos * hora) / (tps * 3600.0) * 1e6 if tps else None
        saida.append((m, nos, rel, nos_seg, nos_seg / base, custo_item, tps, por_1m))

    print("# Fase M -- custo da rota assincrona\n")
    print("Preco: r5.large a US$ %.4f/hora, %s, consultado em %s."
          % (hora, pr["regiao"], pr["consultado_em"]))
    print("Publicado pela AWS em %s.\n" % pr["publicado_pela_aws_em"])
    print("| motor | nos | relogio/item | **nos x relogio** | **relativo** | US$/item | tok/s | US$/1M tokens |")
    print("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for m, nos, rel, ns, rl, ci, tps, p1m in saida:
        print("| %s | %d | %.1f s | **%.0f** | **%.1fx** | %.5f | %s | %s |"
              % (m, nos, rel, ns, rl, ci,
                 ("%.2f" % tps) if tps else "-",
                 ("%.2f" % p1m) if p1m else "-"))
    print("\n**A coluna que nao depende de preco e a `nos x relogio`.** Ela e a")
    print("razao entre motores e vale em qualquer regiao e qualquer contrato,")
    print("porque todas as instancias sao do mesmo tipo. As duas colunas em")
    print("dolar valem na regiao e na data do precos.json, e so.")


if __name__ == "__main__":
    main()
