#!/bin/sh
# Medicao padronizada do motor que esta no ar. Rodar no master.
#
# Existe para uma razao so: comparar fases exige o MESMO prompt, o MESMO
# tamanho, o MESMO caminho de rede e as MESMAS defesas contra cache.
#
#   sh medir.sh                 # 3 execucoes, prompt curto
#   N=5 sh medir.sh             # 5 execucoes
#   TOKENS=2000 sh medir.sh     # prompt longo (~2000 tokens), cenario RAG
#   TOKENS=8000 PROMPT_TOKENS=8161 sh medir.sh   # reaproveita a contagem
#
# ---------------------------------------------------------------------------
# DUAS DEFESAS QUE O SCRIPT PRECISA TER, E POR QUE
# ---------------------------------------------------------------------------
#
# 1. NONCE no inicio de cada prompt.
#
#    O llama-server reaproveita o KV cache do slot: se o prompt comeca igual
#    ao da requisicao anterior, ele NAO refaz o prefill daquele prefixo. Medir
#    prefill mandando o mesmo prompt tres vezes mede, na pratica, o cache --
#    e foi o que aconteceu na primeira comparacao Fase A x Fase B: a execucao
#    1 deu TTFT de 5,02 s e as seguintes 0,3 s.
#
#    O dllama-api tem cache proprio (NaiveCache), mas ele so acerta quando a
#    conversa CRESCE (messages.size() > cacheSize, em dllama-api.cpp): prompt
#    unico repetido nao acerta nada. Ou seja, as duas engines tem politicas de
#    cache DIFERENTES, e comparar sem desligar as duas compara cache, nao
#    engine.
#
#    O nonce vai na PRIMEIRA posicao de proposito: cache de prefixo so
#    reaproveita prefixo comum, entao mexer no inicio invalida tudo. Nonce no
#    fim nao resolveria nada.
#
# 2. AQUECIMENTO explicito antes das execucoes medidas.
#
#    Isto NAO contradiz o nonce. Sao dois efeitos diferentes:
#
#    - cache de KV: reaproveita o PROMPT anterior. E o que o nonce mata,
#      porque medir prefill com cache mede o cache.
#    - page-in do modelo: a primeira requisicao depois que o pod sobe pagina
#      17 GiB de mmap do EBS para a RAM. Nao tem nada a ver com o prompt, e
#      aparece como um outlier na primeira execucao: medimos TTFT de 5,02 s
#      numa execucao seguida de 0,32 s, e de 7,20 s numa primeira execucao
#      com nonce.
#
#    O aquecimento e um prompt CURTO e descartado. Curto porque basta tocar
#    os pesos; com prompt de 8.000 tokens um aquecimento custaria 16 min.
#
#    Antes isto acontecia por acidente -- a chamada de contagem de tokens
#    servia de aquecimento. Com PROMPT_TOKENS informado essa chamada nao
#    acontece, entao o aquecimento virou explicito.
#
# 3. prompt_tokens vindo do motor, nao estimado.
#
#    "~2000 tokens" por contagem de palavras erra feio em portugues e erra
#    DIFERENTE em cada tokenizador. O script faz uma chamada nao-streamada com
#    max_tokens=1 e le usage.prompt_tokens do proprio motor, para que o
#    denominador de "ms por token de prefill" seja real.
set -e
N=${N:-3}
TOKENS=${TOKENS:-0}

echo "motor no ar:"
kubectl -n llm get pods -l app=motor \
  -o custom-columns=POD:.metadata.name,NO:.spec.nodeName,FASE:.metadata.labels.fase --no-headers
echo

# Gera o corpo JSON de uma execucao. $1 = destino.
# O prompt padrao comeca com "/no_think": o Qwen3 e hibrido e, com raciocinio
# ligado, o TTFT medido inclui tokens invisiveis (ver faseA/README.md). O
# "/no_think" funciona nas duas engines, diferente de chat_template_kwargs,
# que o dllama-api ignora.
gerar_corpo() {
  TOKENS="$TOKENS" python3 -c '
import json, os, secrets, sys

nonce = secrets.token_hex(8)
alvo = int(os.environ["TOKENS"])

if alvo == 0:
    prompt = f"[{nonce}] /no_think Explique em uma frase o que e paralelismo de tensores."
else:
    # Corpo do prompt longo: texto tecnico repetido ate o tamanho pedido.
    # O conteudo nao importa para prefill -- importa o numero de tokens e a
    # reprodutibilidade. O nonce na frente ja garante prefill completo, entao
    # repetir texto depois dele nao falseia nada.
    base = ("Em inferencia distribuida em CPU, a banda de memoria e o gargalo "
            "dominante: cada token gerado exige ler os pesos ativos da camada, "
            "e o paralelismo de tensores divide essa leitura entre os nos ao "
            "custo de um sincronismo por camada. O pipeline, por outro lado, "
            "serializa os nos e usa pouca rede. ")
    # ~0,65 palavra por token em portugues com tokenizador Qwen; o numero
    # exato vem do motor depois.
    palavras = base.split()
    corpo = []
    while len(corpo) < int(alvo * 0.65):
        corpo.extend(palavras)
    prompt = (f"[{nonce}] /no_think Leia o texto abaixo e resuma em uma frase.\n\n"
              + " ".join(corpo))

json.dump({"prompt": prompt}, sys.stdout)
' > "$1"
}

SEQ=0
postar() { # $1 = arquivo de corpo, $2 = caminho
  SEQ=$((SEQ + 1))
  kubectl -n llm run medir-$$-$SEQ --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    sh -c "cat > /tmp/b.json; curl -s -m 2400 -X POST $2 \
      -H content-type:application/json --data-binary @/tmp/b.json" < "$1"
}

# Quantos tokens de prompt o motor realmente ve. Nonce proprio, para nao
# aquecer o cache com nenhum prompt que sera medido depois.
gerar_corpo /tmp/corpo-conta.json
python3 -c '
import json, sys
p = json.load(open("/tmp/corpo-conta.json"))["prompt"]
json.dump({"messages": [{"role": "user", "content": p}],
           "max_tokens": 1, "temperature": 0}, sys.stdout)
' > /tmp/conta.json
# PROMPT_TOKENS pode vir pronto do ambiente: com prompt de 8.000 tokens a
# chamada de contagem paga um prefill inteiro (~16 min), e o tokenizador e o
# mesmo nas duas fases -- com TOKENS=2000 as duas reportaram 2040 tokens. Entao
# medir a Fase A e a Fase B no mesmo tamanho permite contar uma vez so.
if [ -z "$PROMPT_TOKENS" ]; then
  PROMPT_TOKENS=$(postar /tmp/conta.json http://motor:8080/v1/chat/completions \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["usage"]["prompt_tokens"])' \
    2>/dev/null || echo 0)
  CONTAGEM="contados pelo motor"
else
  CONTAGEM="informados via PROMPT_TOKENS"
fi

# Aquecimento: prompt curto, resposta minima, resultado descartado. Pagina os
# pesos do EBS para a RAM e tira o outlier da primeira execucao medida.
echo "aquecendo o motor (paginar o modelo do EBS)..."
python3 -c '
import json, secrets, sys
json.dump({"messages": [{"role": "user", "content":
           f"[{secrets.token_hex(8)}] /no_think Oi."}],
           "max_tokens": 1, "temperature": 0}, sys.stdout)
' > /tmp/aquece.json
postar /tmp/aquece.json http://motor:8080/v1/chat/completions > /dev/null 2>&1 || true

echo "prompt: $([ "$TOKENS" = 0 ] && echo curto || echo "longo (alvo $TOKENS)") -- $PROMPT_TOKENS tokens $CONTAGEM"
echo "nonce novo em cada execucao, para nao medir cache de prefixo"
echo

for i in $(seq 1 "$N"); do
  gerar_corpo /tmp/corpo-$i.json
  postar /tmp/corpo-$i.json http://langgraph:8000/run \
    | PROMPT_TOKENS="$PROMPT_TOKENS" python3 -c '
import json, sys, os
bruto = sys.stdin.read()
try:
    d = json.loads(bruto)
except Exception:
    print("  resposta nao-JSON:", bruto[:200]); sys.exit(0)
n = int(os.environ.get("PROMPT_TOKENS", "0") or 0)
ttft = d.get("ttft_s", 0.0)
extra = "  prefill=%.0f ms/token" % (ttft * 1000.0 / n) if n else ""
print("  ttft=%.2fs tps=%.2f tokens=%s raciocinio=%s%s" % (
    ttft, d.get("tps", 0), d.get("tokens", 0), d.get("tokens_raciocinio", 0), extra))
' 2>/dev/null || true
done

echo
echo "RAM e CPU por pod de inferencia:"
kubectl -n llm top pods --no-headers 2>/dev/null | sort || \
  echo "  (metrics-server ainda coletando)"
