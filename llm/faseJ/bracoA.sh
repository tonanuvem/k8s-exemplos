#!/bin/sh
# BRACO A da Fase J -- cache frio + AGRUPADO (a ordem padrao).
#
# O braco B (frio + embaralhado) ja esta medido e resgatado. Falta o par.
#
# O braco A parcial da corrida anterior (9 de 20 itens) e DESCARTADO, nao
# retomado: o bateria.sh pula pergunta cujo arquivo ja existe, e os 11 itens
# restantes partiriam de um cache esvaziado pelo restart do lab no meio da
# corrida. Num braco cuja medida E a continuidade de prefixo dentro da
# corrida, retomar mediria uma terceira coisa.
set -u
RAIZ=$HOME
diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

pronto() {
  i=0
  while [ "$i" -lt "${2:-90}" ]; do
    quer=$(kubectl -n llm get deploy "$1" -o jsonpath='{.spec.replicas}' 2>/dev/null)
    tem=$(kubectl -n llm get deploy "$1" -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ -n "$quer" ] && [ "$tem" = "$quer" ] && return 0
    i=$((i + 1)); sleep 10
  done
  echo "  $1 nao ficou pronto ($tem de $quer prontas)"; return 1
}

esfriar() {
  diz "esfriando: motor-rapido e motor-4b a zero"
  kubectl -n llm scale deploy/motor-rapido --replicas=0
  kubectl -n llm scale deploy/motor-4b     --replicas=0
  i=0
  while [ "$i" -lt 30 ]; do
    n=$(kubectl -n llm get pods --no-headers 2>/dev/null \
        | grep -cE 'motor-rapido|motor-4b')
    [ "$n" = "0" ] && break
    i=$((i + 1)); sleep 5
  done
  echo "  pods de rapido/4b restantes: ${n:-?}"
  kubectl -n llm scale deploy/motor-rapido --replicas=2
  kubectl -n llm scale deploy/motor-4b     --replicas=1
  pronto motor-rapido 90 || return 1
  pronto motor-4b     90 || return 1
  diz "motores no ar com cache VAZIO"
}

[ -d "$RAIZ/resultados-fase-I-frio" ] && \
  mv "$RAIZ/resultados-fase-I-frio" "$RAIZ/resultados-fase-I-frio-parcial-descartado"

cd "$RAIZ/faseI" || exit 1
esfriar || { echo "ABORTOU: motores nao subiram"; exit 1; }

diz "BRACO A -- cache frio + AGRUPADO"
MOTORES="rapido quatro" MAXTIME=1800 \
  SAIDA="$RAIZ/resultados-fase-I-frio" sh ./bateria.sh
diz "braco A medido"

# O --referencia le o resultados.csv da pasta apontada, e nenhuma das duas
# pastas tem csv ainda (a corrida anterior morreu antes de avaliar). Entao:
# primeiro avalia A, que GRAVA o csv dele; so depois compara B contra A.
diz "avaliando o braco A (agrupado), que grava o resultados.csv dele"
python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-I-frio" || true
diz "avaliando B (embaralhado) CONTRA A (agrupado), os dois frios"
python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-J-frio" \
        --referencia "$RAIZ/resultados-fase-I-frio" || true
diz "TERMINOU"
