#!/bin/sh
# FASE O -- o gpt-oss-120b na rota assincrona.
#
# Roda no master. Derruba as rotas, sobe os seis ranks e mede.
#
# POR QUE E UM ROTEIRO E NAO COMANDOS A MAO
#
# A fase inteira leva ~45 min e o arranjo e EXCLUSIVO: no meio dela nao existe
# nem o 1,7B nem o 30B. Se a sessao do lab cair com os motores derrubados e os
# ranks no ar, o estado e inutil -- entao o que foi feito tem de estar escrito
# com horario, e a retomada tem de ser obvia.
#
#   sh fase-o.sh            # tudo
#   sh fase-o.sh --subir    # so derruba e sobe, sem medir
#   sh fase-o.sh --medir    # so mede (os ranks ja estao no ar)
set -e
NS=llm
SAIDA=$HOME/resultados-fase-O
ESPERADO=63387346208
# As 5 da rota assincrona -- a rota que esta fase existe para responder --
# mais o sin-05, que custa ~1 min e testa a previsao registrada de que o
# tamanho NAO resolve alucinacao.
ITENS="pag-01 pag-02 pag-03 pag-04 pag-05 sin-05"

diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

conferir_arquivo() {
  diz "conferindo os 59 GiB no node6"
  P=$(kubectl -n $NS get pod -l job-name=baixar-modelo-gptoss -o name | head -1)
  if [ -n "$P" ]; then
    kubectl -n $NS wait --for=condition=complete job/baixar-modelo-gptoss --timeout=1200s
  fi
  # Confere pelo pod de um rank, que monta /models. Se nenhum existe ainda,
  # usa um pod efemero no node6.
  TAM=$(kubectl -n $NS run confere-$$ --rm -i --quiet --restart=Never \
        --image=busybox:1.37 --overrides='{"spec":{"nodeSelector":{"kubernetes.io/hostname":"node6"},"containers":[{"name":"c","image":"busybox:1.37","command":["stat","-c","%s","/models/gguf/gpt-oss-120b-MXFP4.gguf"],"volumeMounts":[{"name":"m","mountPath":"/models"}]}],"volumes":[{"name":"m","hostPath":{"path":"/models","type":"Directory"}}]}}' \
        2>/dev/null | head -1 | tr -d '\r\n')
  # head -1: o "kubectl run -i --rm" imprime a saida DUAS vezes (o attach e,
  # depois, os logs na remocao). Sem isso o tamanho vem duplicado e a
  # conferencia reprova um arquivo correto.
  echo "tamanho no disco: $TAM  (esperado: $ESPERADO)"
  test "$TAM" = "$ESPERADO" || { echo "ABORTANDO: arquivo incompleto"; exit 1; }
}

derrubar_rotas() {
  diz "derrubando as rotas (o arranjo do gpt-oss e exclusivo)"
  kubectl -n $NS delete deploy motor-rapido motor-4b motor-esperto \
    dworker-esperto-1 dworker-esperto-2 dworker-esperto-3 --ignore-not-found
  # O n8n e os LangGraph FICAM: o rank5 divide o node5 com eles, e sao ~600
  # MiB contra 9,84 GiB de camadas. Contaminacao conhecida, registrada na
  # Fase H, e manter o caminho igual e o que torna itens/hora comparavel.
  echo "esperando os pods sairem..."
  for i in $(seq 1 60); do
    N=$(kubectl -n $NS get pods --no-headers 2>/dev/null \
        | grep -cE "motor-(rapido|4b|esperto)|dworker-esperto" || true)
    [ "$N" = "0" ] && break
    sleep 5
  done
  kubectl -n $NS get pods -o wide --no-headers | awk '{print $1, $3, $7}'
}

subir_ranks() {
  diz "subindo os seis ranks e o coordenador"
  kubectl apply -f "$HOME/faseA/40-ranks.yaml"
  kubectl apply -f "$HOME/faseH/40-ranks-extra.yaml"
  for r in 1 2 3 4 5 6; do
    kubectl -n $NS rollout status deploy/rank$r --timeout=600s
  done
  kubectl apply -f "$HOME/faseH/50-gptoss.yaml"
  kubectl apply -f "$HOME/faseH/55-rota-teto.yaml"
  diz "esperando o motor carregar 59 GiB pelos ranks (medido: 16 min 56 s)"
  # NAO usa "rollout status": ele reporta o progressDeadlineSeconds do
  # Deployment, nao o que passamos em --timeout. Com o padrao de 600 s ele
  # devolvia "exceeded its progress deadline" aos 10 min, e o set -e matava a
  # fase com o motor a caminho. O manifest agora traz 2700 s, mas esperar pela
  # READINESS direto nao depende desse acerto.
  for i in $(seq 1 180); do
    PRONTOS=$(kubectl -n $NS get deploy motor-fase-h \
              -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ "$PRONTOS" = "1" ] && break
    sleep 15
  done
  test "$PRONTOS" = "1" || { echo "ABORTANDO: motor nao ficou pronto"; exit 1; }
  kubectl -n $NS rollout status deploy/langgraph-teto --timeout=900s
  diz "motor e rota no ar"
}

medir() {
  diz "FASE O: 6 itens no gpt-oss-120b (5 assincronos + sin-05)"
  echo "itens: $ITENS"
  # MAXTIME=1800: um item de uma pagina foi previsto em 5 min 39 s, e os 900 s
  # do default nao deixam margem para a previsao estar errada para cima.
  cd "$HOME/faseI"
  PERGUNTAS="$ITENS" MOTORES=teto MAXTIME=1800 SAIDA="$SAIDA" sh ./bateria.sh
  diz "FASE O terminou"
  ls -la "$SAIDA" | tail -10
}

case "${1:-}" in
  --subir) conferir_arquivo; derrubar_rotas; subir_ranks ;;
  --medir) medir ;;
  *)       conferir_arquivo; derrubar_rotas; subir_ranks; medir ;;
esac
