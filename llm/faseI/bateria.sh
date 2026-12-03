#!/bin/sh
# Bateria da Fase I: as 10 perguntas em cada motor, uma por vez. Rodar no master.
#
#   sh bateria.sh --montar        # so monta bateria.json (entrada do fluxo n8n)
#   sh bateria.sh                 # roda tudo e grava um arquivo por resposta
#   MOTORES=rapido sh bateria.sh  # so um motor
#   EMBARALHAR=1 sh bateria.sh    # ordem aleatoria -- a rodada de controle da Fase J
#   SAIDA=~/fase-I-b sh bateria.sh
#
# ---------------------------------------------------------------------------
# POR QUE ISTO EXISTE, SE O n8n CONDUZ A BATERIA
# ---------------------------------------------------------------------------
#
# Duas razoes, e nenhuma e desconfianca do n8n:
#
# 1. Montar o prompt a partir dos anexos -- ler arquivo, concatenar, resolver
#    o formato -- e trabalho de script, nao de no de fluxo. Fazer isso em nos
#    de Code deixaria a parte mais importante da bateria (o prompt exato que
#    foi enviado) escondida dentro do SQLite do n8n.
#
# 2. A MEDICAO nao pode depender de um import de UI dar certo. Este script
#    fala com o mesmo Service, pelo mesmo caminho instrumentado, e grava no
#    MESMO esquema de arquivo que o fluxo do n8n grava -- entao o avaliar.py
#    nao distingue qual dos dois produziu o resultado.
#
# O fluxo do n8n le a saida de "--montar" e dispara os mesmos itens. Ele serve
# para acompanhar pelo canvas e para a rota de producao; este script serve para
# a medicao.
#
# ---------------------------------------------------------------------------
# DUAS DECISOES DE METODO QUE DIFEREM DO medir.sh, DE PROPOSITO
# ---------------------------------------------------------------------------
#
# SEM NONCE. O medir.sh poe um nonce na frente de cada prompt para impedir o
# reuso de prefixo, porque medir prefill com cache mede o cache. Aqui e o
# contrario: tres perguntas compartilham o mesmo anexo de uma pagina, e o
# reuso de prefixo e OBJETO DE MEDICAO (Fase J), nao contaminacao. Por isso a
# ordem padrao e AGRUPADA por anexo, e EMBARALHAR=1 da a rodada de controle --
# as duas rodadas, comparadas, sao o experimento de cache de prefixo.
#
# COM AQUECIMENTO, e descartado. A primeira requisicao depois que o pod sobe
# pagina o modelo do EBS para a RAM: medimos TTFT de 7,20 s onde o regime era
# 1,8 s. O aquecimento e um prompt curto, nao entra em nenhum arquivo, e roda
# UMA vez por motor.
set -e

PERG=${PERG:-$(dirname "$0")/perguntas.json}
BASE=$(cd "$(dirname "$PERG")" && pwd)
SAIDA=${SAIDA:-$HOME/resultados-fase-I}
MOTORES=${MOTORES:-}
EMBARALHAR=${EMBARALHAR:-0}
NS=${NS:-llm}
# Teto por item. 900 s serve para os motores das rotas; o de teto
# (gpt-oss-120b) tem item de uma pagina PREVISTO em 5 min 39 s, e uma
# previsao estourada no meio da bateria custa 15 min e deixa buraco.
MAXTIME=${MAXTIME:-900}
# Intervalo da amostragem de CPU/memoria, em segundos. 5 s da ~4 amostras
# no item mais curto medido (18 s) e ~60 no mais longo (317 s).
AMOSTRA=${AMOSTRA:-5}

mkdir -p "$SAIDA"

# ---------------------------------------------------------------------------
# 1. Monta a lista de itens: um por (pergunta, motor), com o prompt pronto.
# ---------------------------------------------------------------------------
PERG="$PERG" BASE="$BASE" SAIDA="$SAIDA" MOTORES="$MOTORES" \
EMBARALHAR="$EMBARALHAR" python3 - > /tmp/bateria.json <<'PYEOF'
import json, os, random, sys

d = json.load(open(os.environ["PERG"]))
base = os.environ["BASE"]
saida = os.environ["SAIDA"]
so = [m for m in os.environ.get("MOTORES", "").replace(",", " ").split() if m]
motores = {k: v for k, v in d["motores"].items() if not so or k in so}

itens = []
for mnome, m in motores.items():
    perguntas = list(d["perguntas"])
    # O motor de teto roda um subconjunto: a bateria inteira nele custaria
    # 34 min. Metade de cada rota, para nao enviesar a comparacao.
    #
    # PERGUNTAS=pag-01,sin-05 roda SO esses ids e tem precedencia sobre o
    # subconjunto. Existe para a Fase O: no motor de teto um item de uma
    # pagina custa ~5 min, entao quais itens rodar e decisao de orcamento, e
    # tem de ficar explicita no comando que rodou -- nao escondida numa regra
    # de "metade de cada rota".
    so_ids = [x for x in os.environ.get("PERGUNTAS", "").replace(",", " ").split() if x]
    n = m.get("subconjunto")
    if so_ids:
        perguntas = [p for p in perguntas if p["id"] in so_ids]
    elif n:
        por_rota = {}
        for p in perguntas:
            por_rota.setdefault(p["rota"], []).append(p)
        perguntas = [p for r in por_rota for p in por_rota[r][: n // len(por_rota)]]
    for p in perguntas:
        fmt = d["formatos"][p["formato"]]
        # FEWSHOT=1 prepende tres exemplos (Fase T-3). Eles ensinam
        # COMPORTAMENTO -- responder so o pedido, no formato pedido, e dizer
        # que nao sabe quando nao sabe --, nao resposta: nenhum exemplo e uma
        # pergunta da bateria.
        exemplos = []
        if os.environ.get("FEWSHOT") == "1":
            for ex in d.get("fewshot", {}).get("exemplos", []):
                fex = d["formatos"][ex["formato"]]
                exemplos.append("Pergunta: %s\n%s\nResposta: %s\n"
                                % (ex["pergunta"], fex["instrucao"], ex["resposta"]))
            if exemplos:
                exemplos = ["Exemplos de como responder:\n\n"] + exemplos + ["\n"]
        # O /no_think vai no FIM, nao no comeco.
        #
        # Com ele na frente, numa tarefa que pede para AVALIAR um texto, o
        # marcador vira parte do texto avaliado: o Qwen3-30B-A3B respondeu
        # "o uso de 'no_think' no inicio parece ser um comando ou erro de
        # digitacao, o que torna o texto confuso" -- e criticou o nosso
        # marcador como se fosse do cliente. Em prompt curto isso nao
        # aparecia; com anexo, contamina a medicao de qualidade.
        partes = list(exemplos)
        if p.get("anexo"):
            partes.append(open(os.path.join(base, p["anexo"])).read().strip())
            partes.append("\n\n")
        partes.append(p["pergunta"])
        partes.append("\n\n")
        partes.append(fmt["instrucao"])
        partes.append(" /no_think")
        itens.append({
            "pergunta_id": p["id"], "rota": p["rota"], "anexo": p.get("anexo"),
            "motor": mnome, "modelo": m["modelo"], "topologia": m["topologia"],
            "url": m["url"], "prompt": "".join(partes),
            "arquivo_saida": os.path.join(
                saida, "%s-%s%s.json" % (p["id"], mnome,
                                         "-fewshot" if os.environ.get("FEWSHOT") == "1" else "")),
            "fewshot": os.environ.get("FEWSHOT") == "1",
        })

# Ordem: agrupada por (motor, anexo) -- o anexo repetido em sequencia e o que
# da chance ao reuso de prefixo. Embaralhada e o controle.
if os.environ.get("EMBARALHAR") == "1":
    random.seed(20261129)
    random.shuffle(itens)
else:
    itens.sort(key=lambda i: (i["motor"], i["anexo"] or "", i["pergunta_id"]))

json.dump({"itens": itens}, sys.stdout, ensure_ascii=False, indent=2)
PYEOF

TOTAL=$(python3 -c 'import json;print(len(json.load(open("/tmp/bateria.json"))["itens"]))')
echo "bateria montada: $TOTAL itens  (ordem: $([ "$EMBARALHAR" = 1 ] && echo embaralhada || echo 'agrupada por anexo'))"

if [ "$1" = "--montar" ]; then
  cp /tmp/bateria.json "$SAIDA/bateria.json"
  echo "escrito: $SAIDA/bateria.json"
  echo
  # /models/rotas e NAO /models/n8n: os nos de arquivo do n8n so enxergam
  # /models/rotas (N8N_RESTRICT_FILE_ACCESS_TO), e /models/n8n -- onde moram o
  # SQLite e as credenciais do proprio n8n -- fica de fora de proposito.
  # Copiar para /models/n8n faz o fluxo falhar com "Access to the file is not
  # allowed", e a dica aqui apontava para la.
  echo "para o fluxo do n8n:"
  echo "  kubectl -n $NS cp $SAIDA/bateria.json $NS/\$(kubectl -n $NS get pod -l app=n8n -o name | cut -d/ -f2):/models/rotas/bateria/bateria.json"
  exit 0
fi

# ---------------------------------------------------------------------------
# 2. Dispara. Um item por vez; o pod de curl e efemero, igual ao medir.sh.
# ---------------------------------------------------------------------------
SEQ=0
postar() { # $1 = arquivo com o corpo, $2 = url
  SEQ=$((SEQ + 1))
  kubectl -n "$NS" run bateria-$$-$SEQ --rm -i --quiet --restart=Never \
    --image=curlimages/curl:8.11.1 -- \
    sh -c "cat > /tmp/b.json; curl -s -m $MAXTIME -X POST $2 \
      -H content-type:application/json --data-binary @/tmp/b.json" < "$1"
}

AQUECIDO=""
I=0
while [ "$I" -lt "$TOTAL" ]; do
  IDX=$I
  I=$((I + 1))
  eval "$(IDX=$IDX python3 - <<'PYEOF'
import json, os, shlex
it = json.load(open("/tmp/bateria.json"))["itens"][int(os.environ["IDX"])]
for k in ("pergunta_id", "motor", "url", "arquivo_saida", "rota"):
    print(f"IT_{k.upper()}={shlex.quote(str(it[k]))}")
json.dump({"prompt": it["prompt"]}, open("/tmp/corpo.json", "w"))
PYEOF
)"

  if [ -f "$IT_ARQUIVO_SAIDA" ]; then
    echo "  [$I/$TOTAL] $IT_PERGUNTA_ID/$IT_MOTOR -- ja respondida, pulando"
    continue
  fi

  # Aquecimento por motor, descartado.
  case " $AQUECIDO " in
    *" $IT_MOTOR "*) ;;
    *)
      echo "aquecendo $IT_MOTOR (paginar o modelo do EBS)..."
      echo '{"prompt":"/no_think Oi."}' > /tmp/aquece.json
      postar /tmp/aquece.json "$IT_URL" > /dev/null 2>&1 || true
      AQUECIDO="$AQUECIDO $IT_MOTOR"
      ;;
  esac

  # AMOSTRAGEM DE CPU E MEMORIA -- durante a geracao, nao antes e depois.
  #
  # Num lab cuja premissa e inferencia em CPU sem GPU, nao registrar CPU e um
  # buraco. E a Fase H ja deu a pista do que vai aparecer: os ranks ficaram em
  # ~300 m de 2.000 m disponiveis enquanto o gpt-oss-120b gerava a 1,94 tok/s
  # -- 120B de pesos, 12 vCPU somados, processador OCIOSO. O gargalo e banda
  # de memoria, nao calculo.
  #
  # Amostrar antes e depois mediria o cluster parado. Entao um laco em
  # segundo plano enquanto o item roda, e guarda-se o PICO por pod. O
  # metrics-server ja roda no kube-system desde a criacao do cluster.
  #
  # Tudo com "|| true": instrumento que derruba a medicao e pior que
  # instrumento ausente.
  rm -f /tmp/top.$$
  ( while :; do
      kubectl -n "$NS" top pod --no-headers 2>/dev/null >> /tmp/top.$$ || true
      sleep "$AMOSTRA"
    done ) &
  TOPPID=$!

  T0=$(date +%s)
  postar /tmp/corpo.json "$IT_URL" > /tmp/resp.json 2>/dev/null || true
  T1=$(date +%s)

  kill "$TOPPID" 2>/dev/null || true
  wait "$TOPPID" 2>/dev/null || true
  # Pico de CPU (m) e de memoria (Mi) por pod, do que foi amostrado.
  python3 - "/tmp/top.$$" > /tmp/recursos.json <<'PYTOP' || echo '{}' > /tmp/recursos.json
import json, sys, os
pico = {}
caminho = sys.argv[1]
if os.path.exists(caminho):
    for linha in open(caminho, encoding="utf-8", errors="replace"):
        partes = linha.split()
        if len(partes) < 3:
            continue
        pod, cpu, mem = partes[0], partes[1], partes[2]
        try:
            c = int(cpu.rstrip("m")) if cpu.endswith("m") else int(float(cpu) * 1000)
            m = int(mem.rstrip("Mi")) if mem.endswith("Mi") else 0
        except ValueError:
            continue
        a = pico.get(pod, (0, 0))
        pico[pod] = (max(a[0], c), max(a[1], m))
# So os tres que mais consumiram: o registro nao e lugar de despejar o
# namespace inteiro a cada item.
top3 = sorted(pico.items(), key=lambda kv: -kv[1][0])[:3]
json.dump({"amostras": sum(1 for _ in open(caminho, encoding="utf-8", errors="replace")) if os.path.exists(caminho) else 0,
           "pico": {k: {"cpu_m": v[0], "mem_mi": v[1]} for k, v in top3}},
          sys.stdout)
PYTOP
  rm -f /tmp/top.$$

  IDX=$IDX T0=$T0 T1=$T1 MAXTIME=$MAXTIME python3 - <<'PYEOF'
import json, os, datetime
it = json.load(open("/tmp/bateria.json"))["itens"][int(os.environ["IDX"])]
t0, t1 = int(os.environ["T0"]), int(os.environ["T1"])
try:
    r = json.load(open("/tmp/resp.json"))
except Exception:
    r = {}
try:
    _recursos = json.load(open("/tmp/recursos.json"))
except Exception:
    _recursos = {}
_bruto = ""
try:
    _bruto = open("/tmp/resp.json", encoding="utf-8", errors="replace").read()
except Exception:
    pass
_resp = (r.get("resposta") or "") if isinstance(r, dict) else ""
if _resp.strip():
    _classe_erro, _detalhe_erro = None, None
elif not _bruto.strip():
    # curl -m devolve corpo vazio quando estoura o tempo; o relogio do item
    # bate com MAXTIME quando foi isso.
    _dur = int(os.environ["T1"]) - int(os.environ["T0"])
    _timeout = _dur >= int(os.environ.get("MAXTIME", "900")) - 5
    _classe_erro = "timeout" if _timeout else "sem_resposta"
    _detalhe_erro = "corpo vazio apos %ss" % _dur
elif isinstance(r, dict) and "resposta" in r:
    _classe_erro, _detalhe_erro = "vazio", "o motor respondeu em branco"
else:
    _classe_erro, _detalhe_erro = "outro", _bruto[:200]
reg = {
    "fase": "I", "pergunta_id": it["pergunta_id"], "rota": it["rota"],
    "anexo": it["anexo"], "motor": it["motor"], "modelo": it["modelo"],
    "topologia": it["topologia"],
    "resposta": r.get("resposta", ""), "raciocinio": r.get("raciocinio", ""),
    # prompt_tokens vem do motor; o LangGraph nao o devolve hoje, entao fica
    # nulo e o avaliar.py deixa V2 (prefill ms/token) VAZIO -- nunca estimado.
    # rota_classificador: o que o no "classificar" do LangGraph decidiu
    # (simples/complexo, por len(prompt) < 200). NAO confundir com "rota", que
    # e a rota de produto da pergunta. Sem este campo nunca saberemos como o
    # roteador dividiu o trafego -- hoje a aula apenas AFIRMA que ele funciona.
    # E a Fase K, planejada em 29/11 e nunca medida.
    "rota_classificador": r.get("rota"),
    "recursos": _recursos,
    "prompt_tokens": r.get("prompt_tokens"),
    # completion_tokens e cached_tokens passaram a existir com a correcao do
    # LangGraph (cliente openai cru + include_usage). Sem estas duas linhas o
    # registro os descartava: a Fase O-b gravou prompt_tokens e perdeu os
    # outros dois, e foi preciso derivar os gerados de chunk visivel + chunk
    # de raciocinio. cached_tokens e o que explica 754 contra 694: a diferenca
    # de 60 e o prefixo do template de chat, reaproveitado do cache.
    "completion_tokens": r.get("completion_tokens"),
    "cached_tokens": r.get("cached_tokens"),
    "ttfa_s": r.get("ttfa_s"),
    "ttft_s": r.get("ttft_s"), "tps": r.get("tps"),
    "tokens": r.get("tokens"), "tokens_raciocinio": r.get("tokens_raciocinio", 0),
    "relogio_s": t1 - t0,
    "iniciado_em": datetime.datetime.fromtimestamp(t0).astimezone().isoformat(),
    # erro: CLASSE curta, nao texto livre.
    #
    # O padrao GenAI do OpenTelemetry exige baixa cardinalidade em error.type,
    # e a razao vale aqui: a Fase N precisa CONTAR erro por classe depois de
    # matar um rank, e texto livre nao agrega. As classes sao as que este
    # arranjo sabe produzir; qualquer outra cai em "outro".
    #
    #   sem_resposta  o motor devolveu corpo vazio ou nao-JSON
    #   timeout       o curl estourou MAXTIME
    #   vazio         respondeu, mas a resposta e so espaco
    #
    # O detalhe em texto, quando houver, vai em erro_detalhe -- que nao entra
    # em contagem nenhuma.
    "erro": _classe_erro,
    "erro_detalhe": _detalhe_erro,
}
json.dump(reg, open(it["arquivo_saida"], "w"), ensure_ascii=False, indent=2)
print("  [%s/%s] %-10s %-8s ttft=%s tps=%s relogio=%ss %s" % (
    os.environ.get("I", "?"), os.environ.get("TOTAL", "?"),
    it["pergunta_id"], it["motor"],
    reg["ttft_s"], reg["tps"], reg["relogio_s"],
    "" if reg["erro"] is None else "ERRO: " + reg["erro"]))
PYEOF
done

echo
echo "pronto. $TOTAL itens em $SAIDA"
echo "agora: python3 $(dirname "$0")/avaliar.py --resultados $SAIDA"
