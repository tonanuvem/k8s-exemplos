#!/bin/sh
# Mede a rede entre nos do cluster. Rodar no master.
#
# Responde duas perguntas que a documentacao de instancia nao responde:
#
# 1. O "Up to 10 Gbps" do r5.large e BURST, com sistema de credito. Saturar a
#    rede de forma continua derruba a banda para o baseline (~0,74 Gbps) e
#    sobe a latencia. Em tensor parallelism, que sincroniza a cada camada,
#    isso seria fatal -- e e exatamente o tipo de coisa que nao aparece numa
#    medicao curta.
#
#    O Nitro mantem CONTADORES de estouro no driver ENA. Nao e estimativa:
#    se "bw_out_allowance_exceeded" sobe, o credito acabou e a instancia
#    esta sendo limitada naquele instante.
#
#    Os contadores ZERAM no stop/start da instancia, entao valem para a
#    sessao atual do lab. Rodar DEPOIS de uma bateria de inferencia.
#
# 2. Latencia entre nos, que e o piso do sincronismo por camada: o
#    Qwen3-30B-A3B tem 48 camadas, e cada uma paga ao menos um round-trip.
#
# Usa hostNetwork para ver a interface do no de verdade -- de dentro da rede
# do pod o ethtool enxergaria a veth do CNI, nao a ENA.
set -e
NOS=${NOS:-"node1 node2 node3 node4 node5"}

for N in $NOS; do
  echo "=== $N"
  kubectl -n llm run rede-$N --rm -i --quiet --restart=Never \
    --image=nicolaka/netshoot:v0.13 \
    --overrides="{\"spec\":{\"hostNetwork\":true,\"nodeSelector\":{\"kubernetes.io/hostname\":\"$N\"}}}" \
    -- sh -c '
      I=$(ip -o route get 1.1.1.1 | awk "{print \$5}")
      echo "  interface: $I"
      ethtool -S "$I" 2>/dev/null | grep allowance_exceeded | sed "s/^ */  /" \
        || echo "  (driver sem contadores ENA)"
    ' 2>/dev/null || echo "  (falhou)"
done

echo
echo "=== latencia entre pods (atravessa o CNI, como o sincronismo real) ==="
DESTINO=$(kubectl -n llm get pod -l app=dworker,worker=1 -o jsonpath='{.items[0].status.podIP}' 2>/dev/null)
[ -z "$DESTINO" ] && DESTINO=$(kubectl -n llm get pod -l app=rank,rank=1 -o jsonpath='{.items[0].status.podIP}' 2>/dev/null)
if [ -n "$DESTINO" ]; then
  kubectl -n llm run rede-ping --rm -i --quiet --restart=Never \
    --image=nicolaka/netshoot:v0.13 \
    -- ping -c 20 -i 0.2 -q "$DESTINO" 2>/dev/null | tail -2
else
  echo "  (nenhum pod de inferencia no ar para servir de destino)"
fi
