#!/bin/sh
# FASE S -- gpt-oss-20b: o teste mais limpo da regua de parametros ativos.
#
# O arquivo e 1,35x MAIOR que o do Qwen3-14B (11,28 contra 8,38 GiB) e tem UM
# QUARTO dos parametros ativos (3,6B contra 14B). A regua diz que ele roda
# ~3,5x mais rapido APESAR de ser o arquivo maior.
#
# PREVISAO REGISTRADA: 3,2 a 3,9 tok/s nos itens longos, contra 1,00 medido
# no Qwen3-14B e 1,94 no gpt-oss-120b. E nota ACIMA DE 0,80 na nossa bateria,
# contra o "Poor em 4 das 8 tarefas" da matriz da Elastic -- se acontecer,
# fica medido que nota de benchmark nao transfere entre tarefas.
#
#   sh rodar.sh           # tudo
#   sh rodar.sh --subir   # so sobe o motor
#   sh rodar.sh --medir   # so mede
set -e
NS=llm
# A raiz das fases muda conforme a maquina: no master do lab elas ficam
# direto no $HOME; num clone do repositorio, em k8s-exemplos/llm. Descobrir
# em vez de presumir -- presumir aqui derruba a fila inteira na fase 2.
if [ -d "$HOME/k8s-exemplos/llm/faseI" ]; then
  RAIZ="$HOME/k8s-exemplos/llm"
else
  RAIZ="$HOME"
fi
SAIDA=${SAIDA:-$HOME/resultados-fase-S}
diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

subir() {
  diz "subindo o gpt-oss-20b (11,28 GiB) no node6"
  kubectl apply -f "$RAIZ/rotas/19-motor-20b.yaml"
  # Espera por readyReplicas e NAO por rollout status: o
  # progressDeadlineSeconds padrao e 600 s e o download mais a carga podem
  # passar disso. Essa armadilha matou a Fase O uma vez.
  for i in $(seq 1 120); do
    P=$(kubectl -n $NS get deploy motor-20b -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ "$P" = "1" ] && break
    sleep 10
  done
  test "$P" = "1" || { echo "ABORTANDO: motor-20b nao ficou pronto"
    kubectl -n $NS describe deploy motor-20b | tail -25; exit 1; }
  kubectl -n $NS rollout status deploy/langgraph-20b --timeout=600s || true
  diz "no ar -- tempo de download e carga:"
  POD=$(kubectl -n $NS get pod -l rota=vinte -o name | head -1 | cut -d/ -f2)
  kubectl -n $NS logs "$POD" -c baixar-modelo 2>/dev/null | tail -4
  kubectl -n $NS logs "$POD" 2>/dev/null | grep -i "model loaded" | head -1
}

medir() {
  diz "FASE S: as 10 perguntas no gpt-oss-20b"
  cd "$RAIZ/faseI"
  MOTORES=vinte MAXTIME=1800 SAIDA="$SAIDA" sh ./bateria.sh
  diz "avaliando, e comparando com o Qwen3-14B"
  python3 ./avaliar.py --resultados "$SAIDA" \
          --referencia "$RAIZ/faseQ/medicoes/2026-11-30" || true
  diz "FASE S terminou"
}

case "${1:-}" in
  --subir) subir ;;
  --medir) medir ;;
  *)       subir; medir ;;
esac
