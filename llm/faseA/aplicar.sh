#!/bin/sh
# Fase A -- 4 ranks de inferencia distribuida. Rodar no master.
set -e
D=$(dirname "$0")

echo "== 1/4 ranks em node1..node4"
kubectl apply -f "$D/40-ranks.yaml"
for i in 1 2 3 4; do
  kubectl -n llm rollout status deploy/rank$i --timeout=300s
done

echo
echo "== 2/4 baixando o GGUF (17,3 GiB) para /models no node5"
kubectl -n llm delete job baixar-modelo --ignore-not-found
kubectl apply -f "$D/45-modelo.yaml"
kubectl -n llm wait --for=condition=complete job/baixar-modelo --timeout=2400s

echo
echo "== 3/4 zerando o motor provisorio da fase 2"
# O coordenador herda o label "app: motor" para responder no mesmo Service.
# Com os dois no ar o Service balancearia entre 0,5B e 30B.
kubectl -n llm scale deploy/motor --replicas=0

echo
echo "== 4/4 coordenador no node5"
kubectl apply -f "$D/50-coordenador.yaml"
kubectl -n llm rollout status deploy/motor-fase-a --timeout=900s

echo
kubectl -n llm get pods -o wide
echo
echo "A camada de cima nao muda: LangGraph e n8n continuam em motor:8080."
echo "Ajuste so o nome do modelo:"
echo "  kubectl -n llm set env deploy/langgraph MOTOR_MODELO=qwen3-30b-a3b"
