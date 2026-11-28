#!/bin/sh
# Fase F -- o degrau de baixo da escada, em 1 no. Rodar no master.
#
#   sh aplicar.sh          # baixa os dois e mede os dois
#   sh aplicar.sh 4b       # so o Qwen3-4B
#   sh aplicar.sh 17b      # so o Qwen3-1,7B
set -e
D=$(dirname "$0")
LADO=${1:-ambos}

desligar_tudo() {
  # Um motor por vez: o Service "motor" balancearia entre eles, e pods de
  # outras fases seguram RAM nos mesmos nos.
  for d in motor motor-fase-a motor-fase-b motor-fase-c1 motor-fase-c4 \
           motor-fase-d motor-fase-e1 motor-fase-e4 motor-fase-f4b motor-fase-f17b; do
    kubectl -n llm scale deploy/$d --replicas=0 2>/dev/null || true
  done
  for i in 1 2 3; do kubectl -n llm scale deploy/dworker$i --replicas=0 2>/dev/null || true; done
  # Os ranks saem tambem: aqui ninguem distribui, e rank no ar sustentando RAM
  # mudaria a condicao do no.
  for i in 1 2 3 4; do kubectl -n llm scale deploy/rank$i --replicas=0 2>/dev/null || true; done
}

medir() {
  echo "-- prompt curto";              N=3 sh "$D/../medir.sh"
  echo "-- prompt longo (2000 tok)";   N=2 TOKENS=2000 sh "$D/../medir.sh"
}

echo "== baixando Qwen3-4B (2,33 GiB) e Qwen3-1,7B (1,03 GiB)"
kubectl -n llm delete job baixar-modelos-pequenos --ignore-not-found
kubectl apply -f "$D/45-modelos.yaml"
kubectl -n llm wait --for=condition=complete job/baixar-modelos-pequenos --timeout=1800s

kubectl apply -f "$D/50-pequenos.yaml"

if [ "$LADO" = "ambos" ] || [ "$LADO" = "4b" ]; then
  echo; echo "== Qwen3-4B sozinho no node5"
  desligar_tudo
  kubectl -n llm scale deploy/motor-fase-f4b --replicas=1
  kubectl -n llm rollout status deploy/motor-fase-f4b --timeout=900s
  medir
fi

if [ "$LADO" = "ambos" ] || [ "$LADO" = "17b" ]; then
  echo; echo "== Qwen3-1,7B sozinho no node5"
  desligar_tudo
  kubectl -n llm scale deploy/motor-fase-f17b --replicas=1
  kubectl -n llm rollout status deploy/motor-fase-f17b --timeout=900s
  medir
fi

echo
kubectl -n llm get pods -o wide
echo
echo "Para apontar o LangGraph a um deles (o Service nao muda, o alias sim):"
echo "  kubectl -n llm set env deploy/langgraph MOTOR_MODELO=qwen3-4b"
