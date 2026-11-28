#!/bin/sh
# Mede CONCORRENCIA: 1, 2 e 4 requisicoes simultaneas. Rodar no master.
#
#   sh concorrencia.sh           # 1, 2 e 4
#   NIVEIS="1 4" sh concorrencia.sh
#
# ---------------------------------------------------------------------------
# POR QUE ESTE TESTE E O MAIS DECISIVO QUE FALTA
# ---------------------------------------------------------------------------
#
# Toda a comparacao das Fases A e B foi de UMA requisicao por vez, e a medicao
# de CPU mostrou PP deixando cada rank em ~0,4 nucleo contra ~1,9 do TP. Ou
# seja: em pipeline ha CPU ociosa de sobra. Uma aula tem 30 alunos
# perguntando juntos, nao um.
#
# E as duas engines tratam concorrencia de forma OPOSTA, verificado no codigo:
#
#   dllama-api  -- runHttpServer (src/http.cpp) e um laco serial: aceita UMA
#                  conexao, atende do inicio ao fim, so entao aceita a
#                  proxima. Sem thread, sem fork, sem fila de slots. Logo
#                  requisicoes simultaneas ENFILEIRAM no backlog do TCP.
#
#   llama-server -- tem slots (--parallel/-np) e continuous batching. Com
#                  -np 4 atende 4 requisicoes ao mesmo tempo, e em CPU isso
#                  amortiza o gargalo real: le os pesos UMA vez e produz um
#                  token para cada slot, em vez de reler por token.
#
# ATENCAO ao -c: no llama.cpp o -c e o KV TOTAL, dividido entre os slots.
# Com "-c 16384 -np 4" cada slot fica com 4.096. Nao e o mesmo que 16k por
# requisicao, e isso tem de constar de qualquer numero publicado.
#
# ATENCAO ao DEFAULT do -np, que custou uma conclusao errada: o build b12818
# sobe com QUATRO slots sem -np nenhum, com KV unificado. Conferido na linha
# de inicializacao do proprio motor:
#
#   sem -np :  n_slots = 4, n_ctx_slot = 16384, kv_unified = 'true'
#   com -np 4:  n_slots = 4, n_ctx_slot =  4096, kv_unified = 'false'
#
# Logo "sem -np" NAO e um teste de um slot. Para medir um slot de verdade,
# passar "-np 1" explicitamente. A primeira bateria de concorrencia comparou
# duas configuracoes de quatro slots acreditando comparar 4 contra 1.
#
# PREVISAO REGISTRADA ANTES DE MEDIR:
#   TP (dllama)  -> vazao agregada PLANA; latencia cresce linear com a
#                   concorrencia, porque e fila pura.
#   PP (llama.cpp, -np 4) -> vazao agregada CRESCE, talvez 2-3x, porque o
#                   batching amortiza banda de memoria.
# Se der isso, PP ganha o cenario de sala de aula com folga, e a recomendacao
# da matriz de decisao inverte em relacao a Fase B.
set -e
NIVEIS=${NIVEIS:-"1 2 4"}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "motor no ar:"
kubectl -n llm get pods -l app=motor \
  -o custom-columns=POD:.metadata.name,NO:.spec.nodeName,FASE:.metadata.labels.fase --no-headers
echo

corpo() { # $1 = destino do arquivo
  python3 -c '
import json, secrets, sys
json.dump({"prompt": f"[{secrets.token_hex(8)}] /no_think Explique em uma frase o que e paralelismo de tensores."}, sys.stdout)
' > "$1"
}

uma() { # $1 = indice, $2 = arquivo de saida
  corpo "$TMP/c$1.json"
  kubectl -n llm run conc-$$-$1 --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    sh -c "cat > /tmp/b.json; curl -s -m 2400 -X POST http://langgraph:8000/run \
      -H content-type:application/json --data-binary @/tmp/b.json" \
    < "$TMP/c$1.json" > "$2" 2>/dev/null || echo '{}' > "$2"
}

echo "aquecendo..."
uma 0 "$TMP/aquece" || true

for N in $NIVEIS; do
  echo
  echo "=== $N requisicao(oes) simultanea(s)"
  INICIO=$(date +%s.%N)
  I=1
  while [ "$I" -le "$N" ]; do
    uma "$I" "$TMP/r$I" &
    I=$((I + 1))
  done
  wait
  FIM=$(date +%s.%N)

  PAREDE=$(echo "$FIM - $INICIO" | bc)
  cat "$TMP"/r* 2>/dev/null | PAREDE="$PAREDE" NREQ="$N" python3 -c '
import json, os, sys
parede = float(os.environ["PAREDE"]); nreq = int(os.environ["NREQ"])
tot = 0; linhas = []
for linha in sys.stdin.read().split("}{"):
    pass
'
  # Consolida em Python lendo os arquivos direto (mais simples que emendar JSONs).
  PAREDE="$PAREDE" NREQ="$N" DIR="$TMP" python3 -c '
import glob, json, os
parede = float(os.environ["PAREDE"]); nreq = int(os.environ["NREQ"])
tot = 0; n_ok = 0
for f in sorted(glob.glob(os.path.join(os.environ["DIR"], "r*"))):
    try:
        d = json.load(open(f))
    except Exception:
        print("  (resposta invalida em %s)" % os.path.basename(f)); continue
    if not d: print("  (vazia)"); continue
    n_ok += 1
    tot += d.get("tokens", 0)
    print("  req: ttft=%.2fs tps=%.2f tokens=%s" % (
        d.get("ttft_s", 0), d.get("tps", 0), d.get("tokens", 0)))
print("  --> parede=%.2fs  tokens=%d  VAZAO AGREGADA=%.2f tok/s  (%d/%d ok)" % (
    parede, tot, (tot / parede if parede else 0), n_ok, nreq))
'
  rm -f "$TMP"/r*
done

echo
echo "CPU por no durante o teste:"
kubectl -n llm top pods --no-headers 2>/dev/null | sort || echo "  (metrics-server coletando)"
