#!/bin/sh
# Sobe a camada de aplicacao do plano LLM no cluster genai.
# Rodar no master:  sh aplicar.sh
set -e
D=$(dirname "$0")
kubectl apply -f "$D/00-namespace.yaml"
kubectl apply -f "$D/10-motor.yaml"
kubectl apply -f "$D/20-langgraph.yaml"
kubectl apply -f "$D/30-n8n.yaml"
echo
echo "Aguardando o motor baixar o modelo e ficar pronto (ate 5 min)..."
kubectl -n llm wait --for=condition=available deploy/motor --timeout=300s
echo "Aguardando o LangGraph instalar as dependencias (ate 5 min)..."
kubectl -n llm wait --for=condition=available deploy/langgraph --timeout=300s
echo "Aguardando o n8n..."
kubectl -n llm wait --for=condition=available deploy/n8n --timeout=300s
echo
kubectl -n llm get pods -o wide
