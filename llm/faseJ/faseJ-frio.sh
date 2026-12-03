#!/bin/sh
# FASE J COM CACHE FRIO -- refazendo o controle do reuso de prefixo.
#
# POR QUE REFAZER. A Fase J de 03/12 rodou as 10:41Z, logo depois da Fase I
# (10:18-10:41Z), nos MESMOS llama-servers. O EMBARALHAR=1 quebrou a ordem
# agrupada, mas nao o cache: os prefixos das paginas ja estavam no servidor
# desde a Fase I. Resultado: a rodada "de controle" saiu 70% MAIS RAPIDA que
# a referencia -- o oposto da previsao. Mediu cache, nao mediu o controle.
#
# O DESENHO AGORA. Dois bracos, cada um comecando com o motor reiniciado:
#   B) frio + EMBARALHADO  -> sem reuso de prefixo
#   A) frio + AGRUPADO     -> com reuso de prefixo
# A diferenca entre os dois e o efeito do prefixo, e nada mais: mesma sessao,
# mesmos nos, mesmo instrumento, os dois partindo de cache vazio.
#
# Reiniciar e scale 0 -> scale N, nao "rollout restart": o motor-rapido tem 2
# replicas com antiafinidade OBRIGATORIA por no, e um rolling update precisa
# de um no livre para o pod novo antes de derrubar o velho -- com os nos
# ocupados, o update trava em Pending. Scale 0 nao trava.
set -u
RAIZ=$HOME
diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }

pronto() {  # $1 = deploy, $2 = tentativas de 10 s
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
    n=$(kubectl -n llm get pods -l app=motor-rota --no-headers 2>/dev/null \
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
  kubectl -n llm get pods -o wide | grep -E 'motor-rapido|motor-4b'
}

cd "$RAIZ/faseI" || exit 1

esfriar || { echo "ABORTOU: motores nao subiram no braco B"; exit 1; }
diz "BRACO B -- cache frio + EMBARALHADO (a Fase J de verdade)"
EMBARALHAR=1 MOTORES="rapido quatro" MAXTIME=1800 \
  SAIDA="$RAIZ/resultados-fase-J-frio" sh ./bateria.sh
diz "braco B medido"

esfriar || { echo "ABORTOU: motores nao subiram no braco A"; exit 1; }
diz "BRACO A -- cache frio + AGRUPADO (linha de base da mesma sessao)"
MOTORES="rapido quatro" MAXTIME=1800 \
  SAIDA="$RAIZ/resultados-fase-I-frio" sh ./bateria.sh
diz "braco A medido"

diz "avaliando: B (embaralhado) contra A (agrupado), os dois frios"
python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-J-frio" \
        --referencia "$RAIZ/resultados-fase-I-frio" || true
diz "e tambem A contra a Fase I-v2 da fila, para ver se a sessao mudou"
python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-I-frio" \
        --referencia "$RAIZ/resultados-fase-I-v2" || true

diz "TERMINOU"
