#!/bin/sh
# FILA -- todas as fases do Bloco 2, em sequencia, numa sessao de lab.
#
# Roda no master. Cada fase e TOLERANTE A FALHA: uma que quebra nao derruba
# as outras, e o resumo no fim diz quais falharam. A excecao e a validacao
# do instrumento -- se ela falhar, a fila PARA, porque medir seis fases com
# instrumento quebrado e jogar a noite fora.
#
# RETOMAVEL: o bateria.sh pula pergunta cujo arquivo de saida ja existe, e
# cada fase checa a propria pasta antes de comecar. O lab expira sozinho.
#
#   sh fila.sh            # tudo
#   sh fila.sh --de 3     # retoma a partir da fase 3
set -u
RAIZ=$HOME
FALHAS=""
DE=1
[ "${1:-}" = "--de" ] && DE=${2:-1}
N=0

diz() { echo; echo "######## $* -- $(date -u +%Y-%m-%dT%H:%M:%SZ)"; }
fase() {
  N=$((N + 1)); nome=$1; shift
  if [ "$N" -lt "$DE" ]; then echo "[$N] $nome -- pulada (--de $DE)"; return 0; fi
  diz "[$N] $nome"
  if "$@"; then
    diz "[$N] $nome -- ok"
  else
    diz "[$N] $nome -- FALHOU"
    FALHAS="$FALHAS $N:$nome"
  fi
}
pronto() {  # $1 = deploy, $2 = tentativas de 10 s
  # Compara readyReplicas com o DESEJADO, nao com "1".
  #
  # A primeira versao testava == "1" e, no motor-rapido, que tem DUAS
  # replicas, readyReplicas vale 2 -- a comparacao nunca casava. A fila
  # esperou 15 minutos e declarou falha num deployment que estava 2/2
  # Running. Custou um quarto de hora de lab por um "1" escrito a mao.
  i=0
  while [ "$i" -lt "${2:-60}" ]; do
    quer=$(kubectl -n llm get deploy "$1" -o jsonpath='{.spec.replicas}' 2>/dev/null)
    tem=$(kubectl -n llm get deploy "$1" -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ -n "$quer" ] && [ "$tem" = "$quer" ] && return 0
    i=$((i + 1)); sleep 10
  done
  echo "  $1 nao ficou pronto ($tem de $quer prontas)"; return 1
}

# ---------------------------------------------------------------- 1
arranjo_c() {
  kubectl apply -f "$RAIZ/fase2/00-namespace.yaml"
  kubectl apply -f "$RAIZ/fase2/20-langgraph.yaml"
  kubectl apply -f "$RAIZ/fase2/30-n8n.yaml"   || true
  kubectl apply -f "$RAIZ/rotas/10-motor-rapido.yaml"
  kubectl apply -f "$RAIZ/rotas/15-motor-4b.yaml"
  kubectl apply -f "$RAIZ/rotas/17-motor-14b.yaml"
  kubectl apply -f "$RAIZ/rotas/30-langgraph.yaml"
  # Espera por readyReplicas e NAO por rollout status: o
  # progressDeadlineSeconds padrao e 600 s e download mais carga passam
  # disso. Essa armadilha ja matou a Fase O uma vez.
  for d in motor-rapido motor-4b motor-14b; do pronto "$d" 90 || return 1; done
  for d in langgraph-rapido langgraph-4b langgraph-14b; do pronto "$d" 60 || true; done
  kubectl -n llm get pods -o wide --no-headers | awk '{print "  ", $1, $3, $7}'
}

# ---------------------------------------------------------------- 2
validar() { sh "$RAIZ/validar-instrumento.sh"; }

# ---------------------------------------------------------------- 3
fase_I() {
  cd "$RAIZ/faseI"
  MOTORES="rapido quatro quatorze" MAXTIME=1800 \
    SAIDA="$RAIZ/resultados-fase-I-v2" sh ./bateria.sh
  python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-I-v2" \
          --referencia "$RAIZ/faseI/medicoes/2026-11-30-4b" || true
}

# ---------------------------------------------------------------- 4
fase_J() {
  # O controle do reuso de prefixo: EMBARALHAR=1 quebra o agrupamento por
  # anexo. Previsao registrada: a vazao assincrona do 1,7B cai dos 156,5
  # itens/hora para 100-120, e no 14B a queda e proporcionalmente maior,
  # porque la o prefill domina.
  cd "$RAIZ/faseI"
  EMBARALHAR=1 MOTORES="rapido quatro" MAXTIME=1800 \
    SAIDA="$RAIZ/resultados-fase-J" sh ./bateria.sh
  python3 ./avaliar.py --resultados "$RAIZ/resultados-fase-J" \
          --referencia "$RAIZ/resultados-fase-I-v2" || true
}

# ---------------------------------------------------------------- 5
fase_S() { sh "$RAIZ/faseS/rodar.sh"; }

# ---------------------------------------------------------------- 6
fase_R() {
  sh "$RAIZ/faseR/rodar-rag.sh" --subir || return 1
  SAIDA="$RAIZ/resultados-fase-R2" sh "$RAIZ/faseR/rodar-rag.sh" --medir
  # R-3: o mesmo com TOPK=1. Previsao registrada: o rag-02 FALHA, porque a
  # busca errou o primeiro lugar por margem de 0,013 e so acertou porque o
  # segundo trecho veio junto. Nota cai de 1,00 para 0,67.
  diz "R-3: o mesmo corpus com TOPK=1"
  kubectl -n llm set env deploy/langgraph-rag TOPK=1
  kubectl -n llm rollout status deploy/langgraph-rag --timeout=400s || true
  SAIDA="$RAIZ/resultados-fase-R3-topk1" sh "$RAIZ/faseR/rodar-rag.sh" --medir
  kubectl -n llm set env deploy/langgraph-rag TOPK=2
}

# ---------------------------------------------------------------- 7
fase_U() {
  # O juiz julga as respostas da Fase I-v2, que acabaram de ser medidas.
  python3 "$RAIZ/faseU/juiz.py" \
    --respostas "$RAIZ/resultados-fase-I-v2" \
    --perguntas "$RAIZ/faseI/perguntas.json" \
    --juizes rapido quatro quatorze \
    --url http://langgraph-rapido:8000/run \
    --saida "$RAIZ/resultados-fase-U"
}

diz "FILA COMECOU"
fase "arranjo C (1.7B + 4B + 14B)" arranjo_c
if [ "$DE" -le 2 ]; then
  diz "[2] validacao do instrumento"
  if sh "$RAIZ/validar-instrumento.sh"; then
    diz "[2] validacao -- ok"
  else
    diz "[2] validacao -- FALHOU. A FILA PARA AQUI."
    echo "Medir seis fases com instrumento quebrado e jogar a noite fora."
    exit 1
  fi
  N=2
else
  N=2
fi
fase "Fase I com o instrumento novo" fase_I
fase "Fase J -- controle do prefixo"  fase_J
fase "Fase S -- gpt-oss-20b"          fase_S
fase "Fase R-2 e R-3 -- RAG e TOPK"   fase_R
fase "Fase U -- juiz contra gabarito" fase_U

diz "FILA TERMINOU"
if [ -n "$FALHAS" ]; then
  echo "FALHARAM:$FALHAS"
else
  echo "todas as fases passaram"
fi
echo
echo "resultados:"
ls -d "$RAIZ"/resultados-* 2>/dev/null
