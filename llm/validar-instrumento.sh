#!/bin/sh
# ITEM 2.0 -- validar o instrumento ANTES de gastar bateria nele.
#
# Todo o Bloco 1 (CPU por item, rota_classificador, classe de erro, V9 de
# raciocinio, nota_criterios) foi escrito sem cluster e NAO RODOU contra um.
# Duas perguntas custam ~1 minuto; descobrir instrumento quebrado depois de
# 20 minutos de bateria foi exatamente o que aconteceu na Fase R-2, e custou
# a corrida inteira.
#
#   sh validar-instrumento.sh            # no motor rapido
#   MOTORES=quatro sh validar-instrumento.sh
set -e
# A raiz das fases muda conforme a maquina: no master do lab elas ficam
# direto no $HOME; num clone do repositorio, em k8s-exemplos/llm. Descobrir
# em vez de presumir -- presumir aqui derruba a fila inteira na fase 2.
if [ -d "$HOME/k8s-exemplos/llm/faseI" ]; then
  RAIZ="$HOME/k8s-exemplos/llm"
else
  RAIZ="$HOME"
fi
SAIDA=${SAIDA:-$HOME/validacao}
MOTORES=${MOTORES:-rapido}
rm -rf "$SAIDA"; mkdir -p "$SAIDA"

echo "######## validando o instrumento -- $(date -u +%H:%M:%SZ)"
cd "$RAIZ/faseI"
PERGUNTAS="sin-01 pag-01" MOTORES="$MOTORES" SAIDA="$SAIDA" sh ./bateria.sh

echo
echo "######## conferindo os campos novos"
python3 - "$SAIDA" <<'PYEOF'
import json, glob, os, sys
pasta = sys.argv[1]
arquivos = sorted(glob.glob(os.path.join(pasta, "*.json")))
if not arquivos:
    print("FALHOU: nenhum resultado gravado"); raise SystemExit(1)

# campo -> (como extrair, o que e aceitavel)
def pico_cpu(d):
    p = (d.get("recursos") or {}).get("pico") or {}
    return max([v.get("cpu_m", 0) for v in p.values()], default=None)

checagens = [
    ("resposta nao vazia",   lambda d: bool((d.get("resposta") or "").strip())),
    ("prompt_tokens",        lambda d: isinstance(d.get("prompt_tokens"), int)),
    ("completion_tokens",    lambda d: isinstance(d.get("completion_tokens"), int)),
    ("cached_tokens",        lambda d: d.get("cached_tokens") is not None),
    ("ttfa_s",               lambda d: d.get("ttfa_s") is not None),
    ("tokens_raciocinio",    lambda d: d.get("tokens_raciocinio") is not None),
    ("rota_classificador",   lambda d: d.get("rota_classificador") in ("simples", "complexo")),
    ("recursos.amostras>0",  lambda d: ((d.get("recursos") or {}).get("amostras") or 0) > 0),
    ("recursos.pico cpu_m",  lambda d: isinstance(pico_cpu(d), int)),
    ("erro e classe ou None", lambda d: d.get("erro") in (None, "sem_resposta", "timeout", "vazio", "outro")),
]

falhou = 0
for f in arquivos:
    d = json.load(open(f, encoding="utf-8"))
    print("\n--- %s" % os.path.basename(f))
    for nome, teste in checagens:
        try:
            ok = teste(d)
        except Exception as e:
            ok = False
        print("   %-24s %s" % (nome, "ok" if ok else "FALHOU"))
        if not ok:
            falhou += 1
    print("   cpu de pico: %s m | rota: %s | amostras: %s"
          % (pico_cpu(d), d.get("rota_classificador"),
             (d.get("recursos") or {}).get("amostras")))

print("\n%s" % ("TUDO OK" if not falhou else "%d CHECAGEM(NS) FALHARAM" % falhou))
raise SystemExit(1 if falhou else 0)
PYEOF

echo
echo "######## conferindo a nota_criterios"
python3 "$RAIZ/faseI/avaliar.py" --resultados "$SAIDA" 2>/dev/null \
  | grep -E "criterios|^\| $MOTORES" | head -6
echo
echo "######## validacao terminou -- $(date -u +%H:%M:%SZ)"
