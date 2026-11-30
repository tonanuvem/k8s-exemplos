#!/bin/sh
# FECHAR -- o que falta para encerrar a bateria de testes de 30/11/2026.
#
# Roda no master, encadeado, com horario em cada etapa. Pensado para a sessao
# do lab poder cair no meio: cada etapa e idempotente e o log diz onde parou.
#
#   sh fechar.sh            # tudo
#   sh fechar.sh --derrubar # so troca o arranjo
#   sh fechar.sh --medir    # so mede o 14B (o arranjo ja esta de pe)
#
# POR QUE O 30B NAO SOBE AQUI (Arranjo C)
#
# O TP do 30B-A3B pina dworkers no node1, node2 e node3; o Qwen3-14B precisa
# do node1, porque e um dos tres nos cujo disco /models de 10 GB aguenta os
# 8,38 GiB do arquivo (o node4 ja tem o 1,7B e sobram 8,8 GiB). 13 GiB do 14B
# mais 12 GiB do dworker nao cabem num r5.large de 16 GiB.
#
# Nao e perda: a nota do 30B na rota assincrona (0,84) e o relogio dele
# (115,8 s/item) estao MEDIDOS na Fase I-b. O que falta e o 14B, e o alvo de
# comparacao dele e exatamente aquele numero ja em mao.
#
# O GGUF DE 59 GiB NAO SE PERDE
#
# Derrubar os ranks e o coordenador NAO apaga
# /models/gguf/gpt-oss-120b-MXFP4.gguf: e hostPath no EBS do node6. Refazer a
# Fase O depois custa so os 16 min 56 s de carga, zero download.
set -e
NS=llm
diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

derrubar() {
  diz "derrubando o arranjo do gpt-oss (o gguf de 59 GiB fica no disco)"
  kubectl -n $NS delete deploy rank1 rank2 rank3 rank4 rank5 rank6 \
    motor-fase-h langgraph-teto --ignore-not-found
  kubectl -n $NS delete svc rank1 rank2 rank3 rank4 rank5 rank6 \
    motor-teto langgraph-teto --ignore-not-found
  for i in $(seq 1 60); do
    N=$(kubectl -n $NS get pods --no-headers 2>/dev/null \
        | grep -cE "^rank|motor-fase-h|langgraph-teto" || true)
    [ "$N" = "0" ] && break
    sleep 5
  done
  diz "subindo o Arranjo C: 1,7B + 4B + 14B (sem o TP do 30B)"
  kubectl apply -f "$HOME/llm/rotas/10-motor-rapido.yaml"
  kubectl apply -f "$HOME/llm/rotas/15-motor-4b.yaml"
  kubectl apply -f "$HOME/llm/rotas/17-motor-14b.yaml"
  # O 30-langgraph.yaml traz os roteadores do rapido e do esperto; o do
  # esperto sobe e fica sem motor, o que e inofensivo (~120 MiB) e mantem o
  # caminho pronto se o 30B voltar.
  kubectl apply -f "$HOME/llm/rotas/30-langgraph.yaml"
  diz "esperando o 14B baixar 8,38 GiB e carregar"
  # Espera por READINESS, nao por rollout status: o progressDeadlineSeconds
  # padrao e 600 s e o download de 8,38 GiB mais a carga passam disso. Essa
  # armadilha matou a Fase O uma vez.
  for i in $(seq 1 240); do
    P=$(kubectl -n $NS get deploy motor-14b -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ "$P" = "1" ] && break
    sleep 15
  done
  test "$P" = "1" || { echo "ABORTANDO: motor-14b nao ficou pronto"; \
    kubectl -n $NS describe deploy motor-14b | tail -20; exit 1; }
  for d in motor-rapido motor-4b langgraph-14b langgraph-rapido; do
    kubectl -n $NS rollout status deploy/$d --timeout=900s || true
  done
  diz "Arranjo C no ar"
  kubectl -n $NS get pods -o wide --no-headers | awk '{print $1, $3, $7}'
}

medir() {
  diz "FASE Q: as 10 perguntas no Qwen3-14B"
  cd "$HOME/faseI"
  MOTORES=quatorze MAXTIME=1800 SAIDA="$HOME/resultados-fase-Q" sh ./bateria.sh
  diz "avaliando"
  python3 ./avaliar.py --resultados "$HOME/resultados-fase-Q" || true
  diz "FASE Q terminou"
}

case "${1:-}" in
  --derrubar) derrubar ;;
  --medir)    medir ;;
  *)          derrubar; medir ;;
esac
