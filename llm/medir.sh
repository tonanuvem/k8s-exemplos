#!/bin/sh
# Medicao padronizada do motor que esta no ar. Rodar no master.
#
# Existe para uma razao so: comparar fases exige o MESMO prompt, a MESMA
# contagem e o MESMO caminho de rede. A Fase A e a Fase B foram medidas
# com este script.
#
#   sh medir.sh            # 3 execucoes com o prompt padrao
#   N=5 sh medir.sh        # 5 execucoes
#   PROMPT="..." sh medir.sh
#
# O prompt padrao comeca com "/no_think" de proposito. O Qwen3 e hibrido e
# gera um bloco de raciocinio antes da resposta; com ele ligado, o TTFT medido
# inclui ~140 tokens invisiveis e marca ~37 s onde o prefill real e ~0,3 s
# (ver faseA/README.md). O LangGraph desliga isso por chat_template_kwargs
# quando o motor e llama.cpp, mas o dllama-api da Fase B NAO aceita esse
# campo -- "/no_think" e o interruptor que funciona nas duas engines, e por
# isso e ele que esta no prompt padrao.
set -e
N=${N:-3}
PROMPT=${PROMPT:-"/no_think Explique em uma frase o que e paralelismo de tensores."}

echo "motor no ar:"
kubectl -n llm get pods -l app=motor -o custom-columns=POD:.metadata.name,NO:.spec.nodeName,FASE:.metadata.labels.fase --no-headers
echo
echo "prompt: $PROMPT"
echo

BODY=$(printf '{"prompt": "%s"}' "$PROMPT")

for i in $(seq 1 "$N"); do
  SAIDA=$(kubectl -n llm run medir-$i-$$ --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    curl -s -m 900 -X POST http://langgraph:8000/run \
      -H 'content-type: application/json' -d "$BODY" 2>/dev/null)
  echo "$SAIDA" | python3 -c '
import json, sys
try:
    d = json.loads(sys.stdin.read())
except Exception as e:
    print("  resposta nao-JSON:", e); sys.exit(0)
print("  ttft=%.2fs ttfa=%.2fs tps=%.2f tokens=%s raciocinio=%s" % (
    d.get("ttft_s", 0), d.get("ttfa_s", 0), d.get("tps", 0),
    d.get("tokens", 0), d.get("tokens_raciocinio", 0)))
'
done

echo
echo "RAM por pod de inferencia (a prova de que o modelo esta repartido):"
kubectl -n llm top pods --no-headers 2>/dev/null | sort || \
  echo "  (metrics-server ainda coletando)"
