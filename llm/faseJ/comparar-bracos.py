#!/usr/bin/env python3
"""Tabela dos dois bracos da Fase J, dos JSON por resposta.

Uso: comparar-bracos.py <pasta-A-agrupado> <pasta-B-embaralhado>
"""
import json, os, sys, statistics as st

def ler(pasta):
    d = {}
    for f in os.listdir(pasta):
        if not f.endswith(".json"):
            continue
        r = json.load(open(os.path.join(pasta, f), encoding="utf-8"))
        d[(r["pergunta_id"], r["motor"])] = r
    return d

A, B = ler(sys.argv[1]), ler(sys.argv[2])
REPL = {"quatro": 1, "rapido": 2}

print("## Vazao assincrona (itens de pagina)\n")
print("| motor | replicas | agrupado | embaralhado | |")
print("| :--- | ---: | ---: | ---: | :--- |")
for motor in ("quatro", "rapido"):
    a = [A[(f"pag-0{i}", motor)]["relogio_s"] for i in range(1, 6) if (f"pag-0{i}", motor) in A]
    b = [B[(f"pag-0{i}", motor)]["relogio_s"] for i in range(1, 6) if (f"pag-0{i}", motor) in B]
    if len(a) < 5 or len(b) < 5:
        print(f"| {motor} | {REPL[motor]} | INCOMPLETO a={len(a)} b={len(b)} | | |")
        continue
    va, vb = 3600 / st.mean(a), 3600 / st.mean(b)
    print(f"| {motor} | {REPL[motor]} | {va:.1f} itens/h | **{vb:.1f}** | {vb/va-1:+.1%} |")

print("\n## Prefills pagos (cached_tokens == 0)\n")
print("| motor | replicas | agrupado | embaralhado | teto prefixos x replicas |")
print("| :--- | ---: | ---: | ---: | ---: |")
for motor in ("quatro", "rapido"):
    def zeros(D):
        ks = [(f"pag-0{i}", motor) for i in range(1, 6)]
        return [k[0] for k in ks if k in D and D[k].get("cached_tokens") == 0]
    za, zb = zeros(A), zeros(B)
    print(f"| {motor} | {REPL[motor]} | {len(za)} ({', '.join(za)}) | "
          f"{len(zb)} ({', '.join(zb)}) | {2 * REPL[motor]} |")

print("\n## Rota sincrona -- o controle do controle (piso de 2 s)\n")
print("| motor | " + " | ".join(f"sin-0{i}" for i in range(1, 6)) + " |")
print("| :--- | " + " | ".join("---:" for _ in range(5)) + " |")
for motor in ("quatro", "rapido"):
    cels = []
    for i in range(1, 6):
        k = (f"sin-0{i}", motor)
        if k not in A or k not in B:
            cels.append("-"); continue
        x, y = A[k]["relogio_s"], B[k]["relogio_s"]
        mudou = not (abs(y - x) < 2 or abs(y - x) / x < 0.15)
        cels.append(f"{x:.0f}->{y:.0f}s" + (" **!**" if mudou else ""))
    print(f"| {motor} | " + " | ".join(cels) + " |")
