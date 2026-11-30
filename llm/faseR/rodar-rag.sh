#!/bin/sh
# FASE R-2 -- sobe o embedder e o servico de RAG, e mede as tres perguntas.
#
#   sh rodar-rag.sh           # tudo
#   sh rodar-rag.sh --subir   # so sobe
#   sh rodar-rag.sh --medir   # so mede
#
# POR QUE UM ROTEIRO PROPRIO E NAO O bateria.sh
#
# O bateria.sh monta o prompt inteiro -- pergunta + instrucao de formato +
# "/no_think" -- e manda tudo num campo so. Aqui isso quebraria a medicao: o
# texto que vai ao EMBEDDER tem de ser a pergunta crua. Embedar "Qual e o
# prazo de devolucao da Loja Aurora? Responda em uma unica linha, sem
# explicar. /no_think" mede a similaridade da instrucao, nao da pergunta.
# Entao a pergunta e o formato vao em campos separados, e o servico de RAG
# usa cada um no seu lugar.
set -e
NS=llm
BASE=$(cd "$(dirname "$0")" && pwd)
PERG=${PERG:-$BASE/perguntas-rag.json}
SAIDA=${SAIDA:-$HOME/resultados-fase-R2}
mkdir -p "$SAIDA"
diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

subir() {
  diz "subindo o embedder (Qwen3-Embedding-0.6B, 609,5 MiB) e o RAG"
  kubectl apply -f "$BASE/40-rag.yaml"
  kubectl apply -f "$BASE/45-langgraph-rag.yaml"
  # Espera por readyReplicas, nao por rollout status: o
  # progressDeadlineSeconds padrao de 600 s nao cobre download mais carga, e
  # essa armadilha ja matou a Fase O uma vez.
  for alvo in embedder langgraph-rag; do
    echo "esperando $alvo..."
    for i in $(seq 1 120); do
      P=$(kubectl -n $NS get deploy $alvo -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
      [ "$P" = "1" ] && break
      sleep 10
    done
    test "$P" = "1" || { echo "ABORTANDO: $alvo nao ficou pronto"; \
      kubectl -n $NS describe deploy $alvo | tail -25; exit 1; }
  done
  diz "no ar -- custo de indexar o corpus:"
  kubectl -n $NS run saude-$$ --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    curl -s -m 20 http://langgraph-rag:8000/health | head -1
  echo
}

medir() {
  diz "FASE R-2: as 3 perguntas no Qwen3-1.7B COM RAG"
  N=$(python3 -c "import json;print(len(json.load(open('$PERG'))['perguntas']))")
  I=0
  while [ "$I" -lt "$N" ]; do
    IDX=$I; I=$((I + 1))
    eval "$(IDX=$IDX PERG=$PERG python3 - <<'PYEOF'
import json, os, shlex
d = json.load(open(os.environ["PERG"]))
p = d["perguntas"][int(os.environ["IDX"])]
print("IT_ID=%s" % shlex.quote(p["id"]))
print("IT_ROTA=%s" % shlex.quote(p["rota"]))
json.dump({"prompt": p["pergunta"],
           "formato": d["formatos"][p["formato"]]["instrucao"]},
          open("/tmp/corpo-rag.json", "w"), ensure_ascii=False)
PYEOF
)"
    A="$SAIDA/$IT_ID-rag_rapido.json"
    if [ -f "$A" ]; then echo "  [$I/$N] $IT_ID -- ja respondida, pulando"; continue; fi
    T0=$(date +%s)
    kubectl -n $NS run ragq-$$-$I --rm -i --quiet --restart=Never \
      --image=curlimages/curl:8.11.1 -- \
      sh -c "cat > /tmp/b.json; curl -s -m 600 -X POST http://langgraph-rag:8000/run \
        -H content-type:application/json --data-binary @/tmp/b.json" \
      < /tmp/corpo-rag.json > /tmp/resp-rag.json 2>/dev/null || true
    T1=$(date +%s)
    IDX=$IDX PERG=$PERG T0=$T0 T1=$T1 A="$A" python3 - <<'PYEOF'
import json, os, datetime
d = json.load(open(os.environ["PERG"]))
p = d["perguntas"][int(os.environ["IDX"])]
m = d["motores"]["rag_rapido"]
try:
    r = json.load(open("/tmp/resp-rag.json"))
except Exception:
    r = {}
reg = {
    "fase": "R2", "pergunta_id": p["id"], "rota": p["rota"], "anexo": None,
    "motor": "rag_rapido", "modelo": m["modelo"], "topologia": m["topologia"],
    "resposta": r.get("resposta", ""), "raciocinio": r.get("raciocinio", ""),
    "prompt_tokens": r.get("prompt_tokens"),
    "completion_tokens": r.get("completion_tokens"),
    "cached_tokens": r.get("cached_tokens"),
    "ttft_s": r.get("ttft_s"), "ttfa_s": r.get("ttfa_s"), "tps": r.get("tps"),
    "tokens": r.get("tokens"), "tokens_raciocinio": r.get("tokens_raciocinio", 0),
    # O que esta fase existe para medir.
    "embed_s": r.get("embed_s"), "busca_s": r.get("busca_s"),
    "rag_s": r.get("rag_s"), "trechos": r.get("trechos"),
    "similaridades": r.get("similaridades"),
    "relogio_s": int(os.environ["T1"]) - int(os.environ["T0"]),
    "iniciado_em": datetime.datetime.now(datetime.timezone.utc)
                     .replace(microsecond=0).isoformat(),
    "erro": r.get("erro") if isinstance(r, dict) else "resposta vazia",
}
json.dump(reg, open(os.environ["A"], "w"), ensure_ascii=False, indent=1)
print("  %-8s rag=%-6s ttft=%-7s relogio=%ss  trechos=%s" % (
    p["id"], reg["rag_s"], reg["ttft_s"], reg["relogio_s"], reg["trechos"]))
PYEOF
  done
  diz "avaliando"
  python3 "$HOME/faseI/avaliar.py" --resultados "$SAIDA" --perguntas "$PERG" || true
  diz "FASE R-2 terminou"
}

case "${1:-}" in
  --subir) subir ;;
  --medir) medir ;;
  *)       subir; medir ;;
esac
