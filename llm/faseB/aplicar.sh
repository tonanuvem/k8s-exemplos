#!/bin/sh
# Fase B -- distributed-llama (tensor parallelism) em 4 nos. Rodar no master.
set -e
D=$(dirname "$0")

echo "== 1/5 liberando os nos: desligando a Fase A"
# As duas fases nao podem conviver: os ranks da Fase A seguram ~4,3 GB de RAM
# cada um nos mesmos nos onde os workers da Fase B precisam de outros ~4,3 GB.
# Com os dois no ar a medicao perde sentido -- e o Service "motor" balancearia
# entre engines diferentes.
# Voltar e so refazer o scale ao contrario.
kubectl -n llm scale deploy/motor --replicas=0 2>/dev/null || true
kubectl -n llm scale deploy/motor-fase-a --replicas=0 2>/dev/null || true
for i in 1 2 3 4; do
  kubectl -n llm scale deploy/rank$i --replicas=0 2>/dev/null || true
done

echo
echo "== 2/5 workers em node1..node3 (compilam no proprio no, ~5 min)"
kubectl apply -f "$D/40-workers.yaml"

echo
echo "== 3/5 baixando o modelo .m (17,0 GiB) para /models no node5"
kubectl -n llm delete job baixar-modelo-dllama --ignore-not-found
kubectl apply -f "$D/45-modelo.yaml"
kubectl -n llm wait --for=condition=complete job/baixar-modelo-dllama --timeout=2400s

echo
echo "== 4/5 esperando os workers"
for i in 1 2 3; do
  kubectl -n llm rollout status deploy/dworker$i --timeout=900s
done

echo
echo "== 5/5 root no node5 (manda ~13 GB de pesos pela rede na subida)"
kubectl apply -f "$D/50-raiz.yaml"
kubectl -n llm rollout status deploy/motor-fase-b --timeout=1800s

echo
kubectl -n llm get pods -o wide
echo
echo "A camada de cima nao muda: LangGraph e n8n continuam em motor:8080."
echo "Ajuste so o nome do modelo:"
echo "  kubectl -n llm set env deploy/langgraph MOTOR_MODELO=qwen3-30b-a3b-q40"
echo
echo "ATENCAO na medicao: o dllama-api NAO aceita chat_template_kwargs, entao"
echo "o truque de enable_thinking=false da Fase A nao funciona aqui. Para"
echo "desligar o raciocinio do Qwen3, use /no_think no proprio prompt."
