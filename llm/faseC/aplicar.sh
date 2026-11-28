#!/bin/sh
# Fase C -- o MESMO modelo (Qwen3-8B) em 1 no e em 4 nos. Rodar no master.
#
#   sh aplicar.sh          # baixa o modelo e mede os dois lados
#   sh aplicar.sh 1        # so o lado de 1 no
#   sh aplicar.sh 4        # so o lado de 4 nos
set -e
D=$(dirname "$0")
LADO=${1:-ambos}

desligar_tudo() {
  # Uma engine por vez: o Service "motor" balancearia entre elas, e os pods
  # das outras fases seguram RAM nos mesmos nos.
  for d in motor motor-fase-a motor-fase-b motor-fase-c1 motor-fase-c4; do
    kubectl -n llm scale deploy/$d --replicas=0 2>/dev/null || true
  done
  for i in 1 2 3; do kubectl -n llm scale deploy/dworker$i --replicas=0 2>/dev/null || true; done
}

echo "== baixando o Qwen3-8B (4,68 GiB)"
kubectl -n llm delete job baixar-modelo-8b --ignore-not-found
kubectl apply -f "$D/45-modelo.yaml"
kubectl -n llm wait --for=condition=complete job/baixar-modelo-8b --timeout=1200s

if [ "$LADO" = "ambos" ] || [ "$LADO" = "1" ]; then
  echo
  echo "== 1 NO: Qwen3-8B sozinho no node5"
  desligar_tudo
  # Os ranks tambem saem: em 1 no eles nao participam, e deixa-los no ar
  # sustentando RAM mudaria a condicao do no.
  for i in 1 2 3 4; do kubectl -n llm scale deploy/rank$i --replicas=0 2>/dev/null || true; done
  kubectl apply -f "$D/50-um-no-e-quatro.yaml"
  kubectl -n llm scale deploy/motor-fase-c4 --replicas=0
  kubectl -n llm scale deploy/motor-fase-c1 --replicas=1
  kubectl -n llm rollout status deploy/motor-fase-c1 --timeout=900s
  echo "-- prompt curto"; N=3 sh "$D/../medir.sh"
  echo "-- prompt longo (2000 tokens)"; N=2 TOKENS=2000 sh "$D/../medir.sh"
fi

if [ "$LADO" = "ambos" ] || [ "$LADO" = "4" ]; then
  echo
  echo "== 4 NOS: Qwen3-8B repartido pelos ranks da Fase A"
  desligar_tudo
  for i in 1 2 3 4; do kubectl -n llm scale deploy/rank$i --replicas=1; done
  for i in 1 2 3 4; do kubectl -n llm rollout status deploy/rank$i --timeout=900s; done
  kubectl apply -f "$D/50-um-no-e-quatro.yaml"
  kubectl -n llm scale deploy/motor-fase-c1 --replicas=0
  kubectl -n llm scale deploy/motor-fase-c4 --replicas=1
  kubectl -n llm rollout status deploy/motor-fase-c4 --timeout=900s
  echo "-- prompt curto"; N=3 sh "$D/../medir.sh"
  echo "-- prompt longo (2000 tokens)"; N=2 TOKENS=2000 sh "$D/../medir.sh"
fi

echo
kubectl -n llm get pods -o wide
echo
echo "LangGraph e n8n nao mudam: as duas variantes herdam app=motor."
echo "  kubectl -n llm set env deploy/langgraph MOTOR_MODELO=qwen3-8b"
