#!/bin/sh
# FASE R-1 -- o orcamento de contexto: quantas paginas cabem numa pergunta.
#
#   MOTOR=rapido PAGINAS="1 2 4 8" sh medir-contexto.sh
#
# ---------------------------------------------------------------------------
# A PERGUNTA, E POR QUE ELA NAO PRECISA DE RAG PARA SER RESPONDIDA
# ---------------------------------------------------------------------------
#
# "Quantas paginas o RAG consegue consumir num tempo viavel" NAO e sobre a
# janela de contexto do modelo: e sobre o PREFILL, que custa ms por token e
# que este projeto ja mede. Recuperar o trecho certo e outra pergunta (Fase
# R-2, com embedder); esta aqui e so de relogio, e por isso nao precisa de
# embedder, nem de banco vetorial, nem de corpus de verdade.
#
# O que varia e UMA coisa so: o numero de paginas no prompt. A pergunta final
# e sempre a mesma, e o texto vem dos anexos reais da Fase I, repetidos ate o
# tamanho pedido -- conteudo real importa para qualidade, nao para prefill.
#
# PREVISAO REGISTRADA: o relogio cresce LINEARMENTE com o numero de paginas, e
# o coeficiente angular e o prefill ja medido (40 ms/token no Qwen3-1.7B, 111
# no Qwen3-30B-A3B TP). Se crescer mais que linear, ha algo na janela de KV
# que ninguem deste projeto entendeu ainda, e vale parar para olhar.
set -e
MOTOR=${MOTOR:-rapido}
PAGINAS=${PAGINAS:-"1 2 4 8"}
NS=${NS:-llm}
SAIDA=${SAIDA:-$HOME/resultados-fase-R}
BASE=$(cd "$(dirname "$0")/../faseI" && pwd)
mkdir -p "$SAIDA"

case "$MOTOR" in
  rapido)  URL=http://langgraph-rapido:8000/run;  MODELO="Qwen3-1.7B" ;;
  esperto) URL=http://langgraph-esperto:8000/run; MODELO="Qwen3-30B-A3B" ;;
  quatro)  URL=http://langgraph-4b:8000/run;      MODELO="Qwen3-4B" ;;
  teto)    URL=http://langgraph:8000/run;         MODELO="gpt-oss-120b" ;;
  *) echo "motor desconhecido: $MOTOR"; exit 1 ;;
esac
echo "motor: $MOTOR ($MODELO) -> $URL"
echo "paginas: $PAGINAS"
echo

SEQ=0
postar() {
  SEQ=$((SEQ + 1))
  kubectl -n "$NS" run ctx-$$-$SEQ --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    sh -c "cat > /tmp/b.json; curl -s -m 2400 -X POST $URL \
      -H content-type:application/json --data-binary @/tmp/b.json" < "$1"
}

# Aquecimento descartado: a primeira requisicao depois que o pod sobe pagina o
# modelo do EBS para a RAM, e isso apareceria como outlier na primeira medida.
echo '{"prompt":"Oi. /no_think"}' > /tmp/aq.json
echo "aquecendo..."
postar /tmp/aq.json > /dev/null 2>&1 || true

for N in $PAGINAS; do
  N="$N" BASE="$BASE" python3 - > /tmp/ctx.json <<'PYEOF'
import json, os, secrets, sys
n = int(os.environ["N"])
base = os.environ["BASE"]
# NONCE NA PRIMEIRA POSICAO. Sem ele esta medicao mede CACHE, nao contexto:
# os prompts de 1, 2, 4 e 8 paginas sao construidos repetindo o mesmo texto
# desde o inicio, entao cada um compartilha prefixo com o anterior e o
# llama-server reaproveita o KV. Foi o que aconteceu na primeira rodada --
# 2 paginas custaram 29,5 s contra 27,6 s de 1 pagina, ou seja, quase de
# graca -- e e a mesma armadilha que o cabecalho do medir.sh descreve.
# Cache de prefixo so reaproveita PREFIXO, entao mexer no inicio invalida tudo.
nonce = secrets.token_hex(8)
texto = []
for arq in ("anexos/comentarios-rede.md", "anexos/email-recebido.md"):
    texto.extend(open(os.path.join(base, arq)).read().split())
# ~0,65 palavra por token com o tokenizador Qwen; 650 tokens = ~422 palavras
alvo = int(n * 650 * 0.65)
corpo = []
while len(corpo) < alvo:
    corpo.extend(texto)
prompt = ("[%s] " % nonce + " ".join(corpo[:alvo])
          + "\n\nCom base em TODO o texto acima, quantas reclamacoes de cobranca aparecem?"
          + "\n\nResponda em uma linha. /no_think")
json.dump({"prompt": prompt, "_palavras": alvo}, sys.stdout)
PYEOF
  PALAVRAS=$(python3 -c 'import json;print(json.load(open("/tmp/ctx.json"))["_palavras"])')
  python3 -c 'import json;d=json.load(open("/tmp/ctx.json"));json.dump({"prompt":d["prompt"]},open("/tmp/ctx-env.json","w"))'
  T0=$(date +%s)
  postar /tmp/ctx-env.json > /tmp/ctx-resp.json 2>/dev/null || true
  T1=$(date +%s)
  N="$N" PALAVRAS="$PALAVRAS" T0="$T0" T1="$T1" MOTOR="$MOTOR" MODELO="$MODELO" \
  SAIDA="$SAIDA" python3 - <<'PYEOF'
import json, os, datetime
n = int(os.environ["N"]); t0 = int(os.environ["T0"]); t1 = int(os.environ["T1"])
try:
    r = json.load(open("/tmp/ctx-resp.json"))
except Exception:
    r = {}
reg = {"fase": "R-1", "paginas": n, "palavras": int(os.environ["PALAVRAS"]),
       "motor": os.environ["MOTOR"], "modelo": os.environ["MODELO"],
       "resposta": r.get("resposta", ""),
       "ttft_s": r.get("ttft_s"), "tps": r.get("tps"), "tokens": r.get("tokens"),
       "tokens_raciocinio": r.get("tokens_raciocinio", 0),
       "relogio_s": t1 - t0,
       "iniciado_em": datetime.datetime.fromtimestamp(t0).astimezone().isoformat(),
       "erro": None if r.get("resposta") else "sem resposta do motor"}
caminho = os.path.join(os.environ["SAIDA"], "ctx-%s-%dpag.json" % (os.environ["MOTOR"], n))
json.dump(reg, open(caminho, "w"), ensure_ascii=False, indent=2)
print("  %d pagina(s)  %5d palavras  ttft=%-8s tps=%-6s relogio=%ss %s" % (
    n, reg["palavras"], reg["ttft_s"], reg["tps"], reg["relogio_s"],
    "" if reg["erro"] is None else "ERRO"))
PYEOF
done
echo
echo "escrito em $SAIDA"
