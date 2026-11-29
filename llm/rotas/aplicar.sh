#!/bin/sh
# Sobe as DUAS rotas de producao (sincrona e assincrona). Rodar no master.
#
#   sh aplicar.sh --conferir    # kubectl apply --dry-run=server, nao muda nada
#   sh aplicar.sh               # sobe de verdade
#
# As duas rotas ficam no ar AO MESMO TEMPO -- e esse e o ponto: a rota sincrona
# atende quem espera, a assincrona esvazia a fila. Isso e diferente de todas as
# fases A a H, em que um motor por vez estava no ar.
#
# A CONTA DE NOS, que decide o replicas do balcao:
#   node1, node2, node3   dworkers do 30B (tensor paralelo)
#   node5                 root do 30B + n8n + os LangGraph
#   node4, node6          sobram para as replicas do Qwen3-1.7B
# Sao SEIS nos de trabalho; o master tem taint de control-plane e nao recebe
# pod nenhum deste projeto. Quatro vao para a rota assincrona, dois sobram.
set -e
D=$(dirname "$0")
NS=${NS:-llm}

if [ "$1" = "--conferir" ]; then
  echo "== conferindo os manifestos contra o apiserver (nada e alterado)"
  for f in "$D"/10-motor-rapido.yaml "$D"/20-motor-esperto.yaml "$D"/30-langgraph.yaml; do
    echo "-- $(basename "$f")"
    kubectl apply --dry-run=server -f "$f"
  done
  exit 0
fi

echo "== 0/5 pre-voo"
kubectl -n "$NS" get ns "$NS" >/dev/null 2>&1 || kubectl get ns "$NS" >/dev/null
# O ConfigMap do app do LangGraph vem da fase2. Este diretorio NAO duplica o
# codigo de proposito -- duas copias divergiriam em silencio.
kubectl -n "$NS" get configmap langgraph-app >/dev/null || {
  echo "FALTA o ConfigMap langgraph-app. Aplique antes: kubectl apply -f ../fase2/20-langgraph.yaml"
  exit 1
}
# O .m convertido vive no /models do node5 e e produzido pelo Job da Fase B.
# Sem ele o root sobe e morre sem encontrar o modelo.
echo "   (se o .m do 30B nao existir no node5, rodar antes: kubectl apply -f ../faseB/45-modelo.yaml)"

echo
echo "== 1/5 liberando os nos: desligando os motores das fases anteriores"
# Um motor de fase antiga no ar disputaria os mesmos nos, e o Service "motor"
# da fase2 balancearia entre engines diferentes sem ninguem notar. Voltar e so
# refazer o scale ao contrario.
for d in motor motor-fase-a motor-fase-b motor-fase-g motor-fase-h; do
  kubectl -n "$NS" scale deploy/$d --replicas=0 2>/dev/null || true
done
for i in 1 2 3 4 5 6; do
  kubectl -n "$NS" scale deploy/rank$i --replicas=0 2>/dev/null || true
  kubectl -n "$NS" scale deploy/dworker$i --replicas=0 2>/dev/null || true
done

echo
echo "== 2/5 rota assincrona: dworkers em node1..node3 (compilam no proprio no)"
kubectl apply -f "$D/20-motor-esperto.yaml"
for i in 1 2 3; do
  kubectl -n "$NS" rollout status deploy/dworker-esperto-$i --timeout=900s
done

echo
echo "== 3/5 rota assincrona: root no node5 (manda ~13 GB de pesos na subida)"
# A readinessProbe tolera 80 falhas de 15 s: a subida medida na Fase B leva
# ~3,5 min ate o /v1/models responder.
kubectl -n "$NS" rollout status deploy/motor-esperto --timeout=1800s

echo
echo "== 4/5 rota sincrona: replicas do Qwen3-1.7B nos nos que sobraram"
kubectl apply -f "$D/10-motor-rapido.yaml"
kubectl -n "$NS" rollout status deploy/motor-rapido --timeout=1800s

echo
echo "== 5/5 um LangGraph por rota"
kubectl apply -f "$D/30-langgraph.yaml"
kubectl -n "$NS" rollout status deploy/langgraph-rapido --timeout=600s
kubectl -n "$NS" rollout status deploy/langgraph-esperto --timeout=600s

echo
kubectl -n "$NS" get pods -o wide
echo
echo "Confira que nenhuma replica do balcao caiu no mesmo no de um dworker:"
echo "  kubectl -n $NS get pods -o wide | sort -k7"
echo
echo "Para medir a rota sincrona sozinha (Fase L, parte a), derrube o esperto"
echo "e espalhe o balcao por todos os seis nos:"
echo "  kubectl -n $NS scale deploy/motor-esperto --replicas=0"
echo "  for i in 1 2 3; do kubectl -n $NS scale deploy/dworker-esperto-\$i --replicas=0; done"
echo "  kubectl -n $NS scale deploy/motor-rapido --replicas=6"
