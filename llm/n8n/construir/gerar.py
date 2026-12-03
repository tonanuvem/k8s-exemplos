import json, os
from comum import *

# ===========================================================================
# 1. chat-sincrono -- o no Gravar que faltava
# ===========================================================================
#
# A rota sincrona respondia e NAO gravava nada: a rota que o aluno mais usa
# era a unica que nao deixava rastro. O Gravar esta na especificacao desde o
# inicio e nunca entrou no export.
#
# Entraram tres nos, nao um: o Set "Inicio" crava o t0 ANTES da chamada (o
# relogio de ponta a ponta nao pode comecar depois dela), o Merge entrega t0 e
# resposta juntos ao Code (que em Python nao alcanca no anterior), e o
# Responder passou a ler do "Montar resultado" por expressao -- antes devolvia
# allIncomingItems, que depois do Gravar seria o item de ARQUIVO, nao o JSON.

MONTA_SINCRONA = '''import time, datetime

ctx = corpo(_items[0]) if len(_items) > 0 else {}
r = corpo(_items[1]) if len(_items) > 1 else {}

t0 = g(ctx, "t0_ms", 0)
relogio = round((time.time() * 1000.0 - t0) / 1000.0, 2) if t0 else None

pergunta = g(g(ctx, "body", {}), "pergunta", "")
resposta = g(r, "resposta", "")

# erro em classe FECHADA, e o detalhe separado: erro de cardinalidade alta
# (mensagem inteira do motor) nao agrupa em painel nenhum.
erro = None
detalhe = ""
if not resposta:
    erro = "sem_resposta"
    detalhe = str(g(r, "error", g(r, "message", "")))[:200]

agora = datetime.datetime.now()
ident = "chat-" + agora.strftime("%Y%m%dT%H%M%S")

return [{"json": {
    "fase": "producao",
    "pergunta_id": ident,
    "rota": "sincrona",
    "anexo": None,
    "motor": "rapido",
    "modelo": g(r, "modelo", "qwen3-1.7b"),
    "topologia": "replicas, 1 por no",
    "pergunta": pergunta,
    "resposta": resposta,
    "raciocinio": g(r, "raciocinio", ""),
    "prompt_tokens": g(r, "prompt_tokens"),
    "completion_tokens": g(r, "completion_tokens"),
    "cached_tokens": g(r, "cached_tokens"),
    "ttft_s": g(r, "ttft_s"),
    "ttfa_s": g(r, "ttfa_s"),
    "tps": g(r, "tps"),
    "tokens": g(r, "tokens"),
    # Guarda, nao indicador: tem de ser 0. Se nao for, o /no_think falhou e
    # aquela linha mediu raciocinio invisivel em vez de prefill.
    "tokens_raciocinio": g(r, "tokens_raciocinio", 0),
    "relogio_s": relogio,
    "iniciado_em": agora.isoformat(),
    "erro": erro,
    "erro_detalhe": detalhe,
    "_arquivo": "__RESULT__/sincrona/" + ident + "-rapido.json",
}}]
'''.replace("__RESULT__", RESULT)

chat = fluxo("rotaChatSincrono", "chat-sincrono", [
    webhook("Entrada", [0, 0], "chat", "rota-sincrona-chat"),
    marcar_t0("Inicio", [200, 0]),
    chamar("Chamar rapido", [400, -100], "http://langgraph-rapido:8000/run",
           "={{ JSON.stringify({ prompt: $json.body.pergunta + ' /no_think' }) }}",
           timeout=60000),
    juntar("Juntar", [600, 0]),
    code("Montar resultado", [800, 0], MONTA_SINCRONA),
    *gravar("Gravar", [1000, 0], [1200, 0], "Montar resultado"),
    no("Responder", "respondToWebhook", 1.1, [1400, 0],
       {"respondWith": "json",
        "responseBody": "={{ JSON.stringify({ resposta: $('Montar resultado').first().json.resposta, ttft_s: $('Montar resultado').first().json.ttft_s, relogio_s: $('Montar resultado').first().json.relogio_s }) }}",
        "options": {}}),
], liga(
    ("Entrada", "Inicio"),
    ("Inicio", "Chamar rapido"),
    ("Inicio", "Juntar", 0, 0),
    ("Chamar rapido", "Juntar", 0, 1),
    ("Juntar", "Montar resultado"),
    ("Montar resultado", "Gravar para arquivo"),
    ("Gravar para arquivo", "Gravar"),
    ("Gravar", "Responder"),
), ativo=True)

json.dump(chat, open("chat-sincrono.json", "w"), ensure_ascii=False, indent=2)
print("chat-sincrono.json:", len(chat["nodes"]), "nos")


# ===========================================================================
# 2. bateria -- o fluxo que mede
# ===========================================================================
#
# As sete baterias de 30/11 e as de 03/12 rodaram por bateria.sh, por ssh no
# master: o n8n nunca conduziu medicao. Este fluxo fecha o buraco.
#
# A ENTRADA E O bateria.json do "bateria.sh --montar", nao o perguntas.json.
# Montar o prompt -- ler o anexo, concatenar, resolver o formato, por o
# /no_think no FIM (na frente, o marcador vira parte do texto avaliado) -- e
# trabalho de script. Em nos de Code, o prompt exato que foi enviado ficaria
# escondido dentro do SQLite do n8n, e o prompt e a parte mais importante da
# medicao.
#
# ESTE FLUXO NAO CALCULA INDICADOR. Quem calcula e o avaliar.py. Duas
# implementacoes do mesmo calculo divergem, e e questao de tempo; este projeto
# ja produziu cinco defeitos de comparador recalculando a mao. O fluxo grava a
# resposta crua e o relogio.

EXPANDIR = '''# Um item por (pergunta, motor), na ordem que o --montar ja definiu:
# AGRUPADA por anexo. A ordem e objeto de medicao (Fase J), nao detalhe -- com
# 1 replica ela nao muda a vazao, com 2 muda 28%. Nao reordenar aqui.
#
# O arquivo_saida do --montar aponta para o home do master, onde o n8n NAO
# pode gravar: os nos de arquivo so enxergam /models/rotas. Reescrito aqui.
it = corpo(_items[0]) if len(_items) > 0 else {}
d = g(it, "conteudo", {})
try:
    d = d[0]
except Exception:
    pass

saida = []
for i in g(d, "itens", []):
    pid = g(i, "pergunta_id", "")
    motor = g(i, "motor", "")
    if not pid or not motor:
        continue
    nome = pid + "-" + motor + ".json"
    saida.append({"json": {
        "pergunta_id": pid,
        "rota": g(i, "rota", ""),
        "anexo": g(i, "anexo"),
        "motor": motor,
        "modelo": g(i, "modelo", ""),
        "topologia": g(i, "topologia", ""),
        "prompt": g(i, "prompt", ""),
        "fewshot": g(i, "fewshot", False),
        "_nome": nome,
        "_arquivo": "__RESULT__/bateria/" + nome,
    }})
return saida
'''.replace("__RESULT__", RESULT)

FILTRAR = '''# RETOMAVEL: pula pergunta cujo arquivo de saida ja existe. Nao e luxo -- o
# lab expira sozinho e ja custou uma bateria pela metade, e um braco da Fase J.
#
# _items chega com DOIS grupos por causa do Merge: os itens de trabalho
# (vindos do Expandir, tem "pergunta_id") e os arquivos ja gravados (vindos do
# Listar feitos, tem "fileName"). Classificado por CHAVE e nao por posicao: o
# Merge pode entregar zero itens de um lado, e ai a posicao mentiria.
feitos = {}
trabalho = []
for i in _items:
    c = corpo(i)
    if g(c, "pergunta_id"):
        trabalho.append(c)
        continue
    nome = str(g(c, "fileName", ""))
    if nome:
        pedacos = nome.replace("\\\\", "/").split("/")
        feitos[pedacos[len(pedacos) - 1]] = True

pendentes = []
for t in trabalho:
    if g(t, "_nome", "") in feitos:
        continue
    pendentes.append({"json": t})
return pendentes
'''

MONTA_BATERIA = '''import time, datetime

# _items[0] = o item de trabalho com o t0 cravado; _items[1] = a resposta do
# motor. O Merge existe porque o Code em Python nao alcanca no anterior.
ctx = corpo(_items[0]) if len(_items) > 0 else {}
r = corpo(_items[1]) if len(_items) > 1 else {}

t0 = g(ctx, "t0_ms", 0)
relogio = round((time.time() * 1000.0 - t0) / 1000.0, 2) if t0 else None

resposta = g(r, "resposta", "")
erro = None
detalhe = ""
if not resposta:
    erro = "sem_resposta"
    detalhe = str(g(r, "error", g(r, "message", "")))[:200]

pid = g(ctx, "pergunta_id", "sem-id")
motor = g(ctx, "motor", "")

return [{"json": {
    "fase": "K",
    "pergunta_id": pid,
    "rota": g(ctx, "rota", ""),
    "anexo": g(ctx, "anexo"),
    "motor": motor,
    # O modelo vem da RESPOSTA, nao do item: o LangGraph devolve qual motor de
    # fato respondeu. Confiar no item gravaria o nome errado sem nenhum aviso
    # se o motor pedido no corpo nao existisse no mapa.
    "modelo": g(r, "modelo", g(ctx, "modelo", "")),
    "topologia": g(ctx, "topologia", ""),
    "prompt_enviado_tokens": g(r, "prompt_tokens"),
    "resposta": resposta,
    "raciocinio": g(r, "raciocinio", ""),
    "prompt_tokens": g(r, "prompt_tokens"),
    "completion_tokens": g(r, "completion_tokens"),
    "cached_tokens": g(r, "cached_tokens"),
    "ttft_s": g(r, "ttft_s"),
    "ttfa_s": g(r, "ttfa_s"),
    "tps": g(r, "tps"),
    "tokens": g(r, "tokens"),
    "tokens_raciocinio": g(r, "tokens_raciocinio", 0),
    "relogio_s": relogio,
    "iniciado_em": datetime.datetime.now().isoformat(),
    "fewshot": g(ctx, "fewshot", False),
    "erro": erro,
    "erro_detalhe": detalhe,
    "_arquivo": g(ctx, "_arquivo", ""),
}}]
'''

RESUMO = '''# Respondidas, falhas por CLASSE e relogio acumulado, para ler no canvas.
# Nao calcula indicador de qualidade: isso e do avaliar.py.
#
# Le do DISCO, e nao do que o laco acumulou: com a gravacao em serie antes do
# retorno ao laco (ver o gravar() em comum.py), o que volta para o laco sao
# itens de ARQUIVO, nao os JSON do resultado. Ler do disco tem a vantagem de
# contar tambem o que corridas anteriores ja deixaram pronto, que e o numero
# certo para uma bateria retomavel.
n = 0
relogio = 0.0
erros = {}
por_motor = {}
for i in _items:
    c = corpo(i)
    # O extractFromFile poe o conteudo parseado em "conteudo", e para um
    # arquivo de um objeto so ele pode vir embrulhado em lista.
    c = g(c, "conteudo", c)
    try:
        c = c[0]
    except Exception:
        pass
    if not g(c, "pergunta_id"):
        continue
    n = n + 1
    # Sem float(): o sandbox tira builtins e so os que o codigo ja em
    # producao usa estao provados (str, len, sorted, round, int). O relogio_s
    # ja vem numero do round() do no anterior.
    relogio = relogio + (g(c, "relogio_s", 0) or 0)
    e = g(c, "erro")
    if e:
        erros[e] = g(erros, e, 0) + 1
    m = g(c, "motor", "?")
    por_motor[m] = g(por_motor, m, 0) + 1

# Sem sum(): mesma razao.
n_erros = 0
for k in erros:
    n_erros = n_erros + erros[k]

return [{"json": {
    "respondidas": n,
    "com_erro": n_erros,
    "erros_por_classe": erros,
    "itens_por_motor": por_motor,
    "relogio_total_s": round(relogio, 1),
    "relogio_medio_s": round(relogio / n, 1) if n else None,
    "onde": "__RESULT__/bateria/",
    "proximo_passo": "python3 faseI/avaliar.py --resultados <pasta> -- o fluxo grava, o avaliar.py calcula",
}}]
'''.replace("__RESULT__", RESULT)

bateria = fluxo("rotaBateria", "bateria", [
    no("Disparar", "manualTrigger", 1, [0, -80], {}),
    webhook_dispara("Disparar por webhook", [0, 80], "bateria", "rota-bateria"),
    ler("Ler bateria", [200, -100], BATERIA + "/bateria.json"),
    extrair("Extrair bateria", [400, -100]),
    code("Expandir", [600, -100], EXPANDIR),
    ler("Listar feitos", [400, 100], RESULT + "/bateria/*.json"),
    juntar("Juntar listas", [800, 0]),
    code("Filtrar pendentes", [1000, 0], FILTRAR),
    no("Uma por vez", "splitInBatches", 3, [1200, 0],
       {"batchSize": 1, "options": {}}),
    marcar_t0("Marcar t0", [1400, 100]),
    chamar("Chamar motor", [1600, 0], "http://langgraph:8000/run",
           "={{ JSON.stringify({ prompt: $json.prompt, motor: $json.motor }) }}"),
    juntar("Juntar item", [1800, 100]),
    code("Montar resultado", [2000, 100], MONTA_BATERIA),
    *gravar("Gravar", [2200, 200], [2400, 200], "Montar resultado"),
    ler("Reler resultados", [1400, -150], RESULT + "/bateria/*.json"),
    extrair("Extrair resumo", [1600, -150]),
    code("Resumo", [1800, -150], RESUMO),
], liga(
    ("Disparar", "Ler bateria"),
    ("Disparar", "Listar feitos"),
    ("Disparar por webhook", "Ler bateria"),
    ("Disparar por webhook", "Listar feitos"),
    ("Ler bateria", "Extrair bateria"),
    ("Extrair bateria", "Expandir"),
    ("Expandir", "Juntar listas", 0, 0),
    ("Listar feitos", "Juntar listas", 0, 1),
    ("Juntar listas", "Filtrar pendentes"),
    ("Filtrar pendentes", "Uma por vez"),
    # splitInBatches v3: saida 0 = done, saida 1 = loop.
    ("Uma por vez", "Reler resultados", 0),
    ("Reler resultados", "Extrair resumo"),
    ("Extrair resumo", "Resumo"),
    ("Uma por vez", "Marcar t0", 1),
    ("Marcar t0", "Chamar motor"),
    ("Marcar t0", "Juntar item", 0, 0),
    ("Chamar motor", "Juntar item", 0, 1),
    ("Juntar item", "Montar resultado"),
    # EM SERIE: monta -> grava -> SO ENTAO volta ao laco. Ramificar aqui
    # (gravar num ramo e voltar ao laco no outro) grava o conteudo de uma
    # iteracao com o nome da seguinte, porque o ramo do laco roda primeiro.
    ("Montar resultado", "Gravar para arquivo"),
    ("Gravar para arquivo", "Gravar"),
    ("Gravar", "Uma por vez"),
), ativo=True)

json.dump(bateria, open("bateria.json", "w"), ensure_ascii=False, indent=2)
print("bateria.json:", len(bateria["nodes"]), "nos")


# ===========================================================================
# 3. comparar -- o contraste do RAG, lado a lado
# ===========================================================================
#
# O resultado mais forte do projeto: a MESMA pergunta errada sem busca e certa
# com busca. Hoje isso roda por script e some num terminal.
#
# O batch = 1 aqui NAO e estilo, e a medicao. Os dois caminhos batem no mesmo
# cluster: disparados em paralelo competem por CPU e os dois relogios saem
# errados -- e errados para MAIS, que e o jeito que nao se percebe. Em serie,
# cada um mede o que mediria sozinho.

DOIS_CAMINHOS = '''# Dois itens: o mesmo prompt por dois caminhos. A pergunta de demonstracao e
# a do sin-05 / rag-01 -- sem busca o 1.7B inventa "14 dias" e o gpt-oss-120b
# inventa "30 dias corridos"; com busca o 1.7B responde 21 dias, que e o que
# o corpus diz.
c = corpo(_items[0]) if len(_items) > 0 else {}
corpo_web = g(c, "body", {})
perg = g(corpo_web, "pergunta", "")
if not perg:
    perg = g(c, "pergunta", "qual e o prazo de devolucao da Loja Aurora?")

prompt = perg + "\\n\\nResponda em uma frase. /no_think"

# "motor_api" e o que vai no CORPO do pedido; "motor" e o que vai no
# REGISTRO. Sao diferentes porque o langgraph-rag nao escolhe motor -- o
# corpo dele leva motor vazio --, mas gravar motor vazio tira a linha do RAG
# da grade do painel, que exige pergunta E motor. Medido: a grade saiu com 6
# linhas para 7 resultados, e a que faltava era justamente a do RAG.
return [
    {"json": {"caminho": "direto", "pergunta": perg, "prompt": prompt,
              "url": "http://langgraph:8000/run",
              "motor_api": "rapido", "motor": "rapido",
              "modelo": "qwen3-1.7b", "topologia": "replicas, 1 por no"}},
    {"json": {"caminho": "rag", "pergunta": perg, "prompt": prompt,
              "url": "http://langgraph-rag:8000/run",
              "motor_api": "", "motor": "rag",
              "modelo": "qwen3-1.7b + RAG", "topologia": "1.7B + embedder"}},
]
'''

MONTA_COMPARAR = '''import time, datetime

ctx = corpo(_items[0]) if len(_items) > 0 else {}
r = corpo(_items[1]) if len(_items) > 1 else {}

t0 = g(ctx, "t0_ms", 0)
relogio = round((time.time() * 1000.0 - t0) / 1000.0, 2) if t0 else None

resposta = g(r, "resposta", "")
erro = None
detalhe = ""
if not resposta:
    erro = "sem_resposta"
    detalhe = str(g(r, "error", g(r, "message", "")))[:200]

caminho = g(ctx, "caminho", "?")
agora = datetime.datetime.now()
ident = "comparar-" + agora.strftime("%Y%m%dT%H%M%S") + "-" + caminho

return [{"json": {
    "fase": "R",
    "pergunta_id": ident,
    "caminho": caminho,
    "rota": "sincrona",
    "anexo": None,
    "motor": g(ctx, "motor", ""),
    "modelo": g(r, "modelo", g(ctx, "modelo", "")),
    "topologia": g(ctx, "topologia", ""),
    "pergunta": g(ctx, "pergunta", ""),
    "resposta": resposta,
    "raciocinio": g(r, "raciocinio", ""),
    "prompt_tokens": g(r, "prompt_tokens"),
    "completion_tokens": g(r, "completion_tokens"),
    "cached_tokens": g(r, "cached_tokens"),
    "ttft_s": g(r, "ttft_s"),
    "tps": g(r, "tps"),
    "tokens": g(r, "tokens"),
    "tokens_raciocinio": g(r, "tokens_raciocinio", 0),
    "relogio_s": relogio,
    "iniciado_em": agora.isoformat(),
    "erro": erro,
    "erro_detalhe": detalhe,
    "_arquivo": "__RESULT__/comparar/" + ident + ".json",
}}]
'''.replace("__RESULT__", RESULT)

MOSTRAR = '''# A tabela de duas colunas, para ler no canvas e devolver pelo webhook.
# Nao julga qual esta certa: quem tem gabarito e o avaliar.py. Aqui so se
# poe as duas respostas lado a lado, que e o que torna a diferenca obvia.
#
# Le do DISCO: com a gravacao em serie antes do retorno ao laco, o que o laco
# acumula sao itens de ARQUIVO. Pega o registro MAIS RECENTE de cada caminho,
# que e o desta chamada -- o fluxo e serial de proposito (batch = 1, para os
# dois caminhos nao competirem por CPU), entao nao ha duas comparacoes em voo.
direto = {}
rag = {}
for i in _items:
    c = corpo(i)
    c = g(c, "conteudo", c)
    try:
        c = c[0]
    except Exception:
        pass
    cam = g(c, "caminho")
    quando = str(g(c, "iniciado_em", ""))
    if cam == "direto":
        if not direto or quando > str(g(direto, "iniciado_em", "")):
            direto = c
    elif cam == "rag":
        if not rag or quando > str(g(rag, "iniciado_em", "")):
            rag = c

def resumo(d):
    return {
        "resposta": g(d, "resposta", ""),
        "modelo": g(d, "modelo", ""),
        "relogio_s": g(d, "relogio_s"),
        "ttft_s": g(d, "ttft_s"),
        "prompt_tokens": g(d, "prompt_tokens"),
        "erro": g(d, "erro"),
    }

perg = g(direto, "pergunta", g(rag, "pergunta", ""))
linhas = [
    "PERGUNTA: " + perg,
    "",
    "SEM BUSCA (" + str(g(direto, "modelo", "?")) + "):",
    "  " + str(g(direto, "resposta", "(sem resposta)")),
    "",
    "COM BUSCA (" + str(g(rag, "modelo", "?")) + "):",
    "  " + str(g(rag, "resposta", "(sem resposta)")),
]

return [{"json": {
    "pergunta": perg,
    "sem_busca": resumo(direto),
    "com_busca": resumo(rag),
    "tabela": "\\n".join(linhas),
}}]
'''

comparar = fluxo("rotaComparar", "comparar", [
    webhook("Entrada", [0, 0], "comparar", "rota-comparar"),
    code("Dois caminhos", [200, 0], DOIS_CAMINHOS),
    no("Um por vez", "splitInBatches", 3, [400, 0],
       {"batchSize": 1, "options": {}}),
    marcar_t0("Marcar t0", [600, 100]),
    chamar("Chamar", [800, 100], "={{ $json.url }}",
           "={{ JSON.stringify({ prompt: $json.prompt, motor: $json.motor_api }) }}",
           timeout=600000),
    juntar("Juntar item", [1000, 100]),
    code("Montar resultado", [1200, 100], MONTA_COMPARAR),
    *gravar("Gravar", [1400, 220], [1600, 220], "Montar resultado"),
    ler("Reler comparacao", [600, -150], RESULT + "/comparar/*.json"),
    extrair("Extrair comparacao", [800, -150]),
    code("Mostrar", [1000, -150], MOSTRAR),
    no("Responder", "respondToWebhook", 1.1, [1200, -150],
       {"respondWith": "allIncomingItems", "options": {}}),
], liga(
    ("Entrada", "Dois caminhos"),
    ("Dois caminhos", "Um por vez"),
    ("Um por vez", "Reler comparacao", 0),
    ("Reler comparacao", "Extrair comparacao"),
    ("Extrair comparacao", "Mostrar"),
    ("Um por vez", "Marcar t0", 1),
    ("Marcar t0", "Chamar"),
    ("Marcar t0", "Juntar item", 0, 0),
    ("Chamar", "Juntar item", 0, 1),
    ("Juntar item", "Montar resultado"),
    # EM SERIE, mesmo motivo da bateria.
    ("Montar resultado", "Gravar para arquivo"),
    ("Gravar para arquivo", "Gravar"),
    ("Gravar", "Um por vez"),
    ("Mostrar", "Responder"),
), ativo=True)

json.dump(comparar, open("comparar.json", "w"), ensure_ascii=False, indent=2)
print("comparar.json:", len(comparar["nodes"]), "nos")


# ===========================================================================
# 4. painel -- ler os resultados sem ssh
# ===========================================================================
#
# O painel MOSTRA; o avaliar.py CALCULA. Um Code que recalculasse indicador
# daria uma segunda implementacao para divergir da primeira, e foi
# recalculando a mao que este projeto produziu cinco defeitos de comparador.
#
# Por isso a "Grade" aqui mostra PRESENCA e relogio por (pergunta, motor) --
# que e progresso, nao qualidade. Nota, acerto objetivo e criterios saem do
# avaliar.py e de nenhum outro lugar.

PROGRESSO = '''# Respondidas, erros por CLASSE e relogio acumulado.
n = 0
relogio = 0.0
erros = {}
por_fase = {}
por_motor = {}
sem_relogio = 0
raciocinio_vazado = 0

for i in _items:
    c = corpo(i)
    d = g(c, "conteudo", c)
    try:
        d = d[0]
    except Exception:
        pass
    pid = g(d, "pergunta_id")
    if not pid:
        continue
    n = n + 1
    r = g(d, "relogio_s")
    if r:
        relogio = relogio + r
    else:
        sem_relogio = sem_relogio + 1
    e = g(d, "erro")
    if e:
        erros[e] = g(erros, e, 0) + 1
    f = g(d, "fase", "?")
    por_fase[f] = g(por_fase, f, 0) + 1
    m = g(d, "motor", "?")
    por_motor[m] = g(por_motor, m, 0) + 1
    # Guarda: tokens_raciocinio tem de ser 0. Se nao for, o /no_think falhou
    # e aquela linha mediu raciocinio invisivel em vez de prefill.
    if g(d, "tokens_raciocinio", 0):
        raciocinio_vazado = raciocinio_vazado + 1

n_erros = 0
for k in erros:
    n_erros = n_erros + erros[k]

return [{"json": {
    "resultados": n,
    "com_erro": n_erros,
    "erros_por_classe": erros,
    "por_fase": por_fase,
    "por_motor": por_motor,
    "relogio_total_s": round(relogio, 1),
    "relogio_medio_s": round(relogio / n, 1) if n else None,
    "sem_relogio": sem_relogio,
    "GUARDA_raciocinio_vazado": raciocinio_vazado,
    "aviso": "nota e acerto objetivo NAO saem daqui: rode faseI/avaliar.py",
}}]
'''

GRADE = '''# Grade pergunta x motor: o que EXISTE e quanto custou. Presenca e relogio
# sao progresso; qualidade e do avaliar.py.
celulas = {}
perguntas = {}
motores = {}
for i in _items:
    c = corpo(i)
    d = g(c, "conteudo", c)
    try:
        d = d[0]
    except Exception:
        pass
    pid = g(d, "pergunta_id")
    m = g(d, "motor")
    if not pid or not m:
        continue
    perguntas[pid] = True
    motores[m] = True
    celulas[pid + "|" + m] = {
        "relogio_s": g(d, "relogio_s"),
        "tokens": g(d, "tokens"),
        "cached_tokens": g(d, "cached_tokens"),
        "erro": g(d, "erro"),
    }

ordem_m = sorted(motores)
linhas = []
cabecalho = "pergunta"
for m in ordem_m:
    cabecalho = cabecalho + " | " + m
linhas.append(cabecalho)
for p in sorted(perguntas):
    linha = p
    for m in ordem_m:
        cel = g(celulas, p + "|" + m)
        if not cel:
            linha = linha + " | -"
        elif g(cel, "erro"):
            linha = linha + " | ERRO"
        else:
            linha = linha + " | " + str(g(cel, "relogio_s", "?")) + "s"
    linhas.append(linha)

return [{"json": {
    "motores": ordem_m,
    "perguntas": sorted(perguntas),
    "celulas": celulas,
    "grade": "\\n".join(linhas),
    "legenda": "valor = relogio em segundos; '-' = nao respondida; qualidade vem do avaliar.py",
}}]
'''

painel = fluxo("rotaPainel", "painel", [
    no("Disparar", "manualTrigger", 1, [0, -80], {}),
    # responseNode e nao onReceived: o painel e rapido e o valor dele e
    # justamente DEVOLVER os numeros -- "ler os resultados sem ssh".
    webhook("Disparar por webhook", [0, 80], "painel", "rota-painel"),
    ler("Listar resultados", [200, 0], RESULT + "/**/*.json"),
    extrair("Extrair", [400, 0]),
    code("Progresso", [600, -100], PROGRESSO),
    code("Grade", [600, 100], GRADE),
    # Merge para a resposta sair com as DUAS visoes num corpo so. Sem ele,
    # Progresso e Grade sao duas folhas paralelas e o webhook nao sabe qual
    # devolver.
    juntar("Juntar painel", [800, 0]),
    no("Responder", "respondToWebhook", 1.1, [1000, 0],
       {"respondWith": "allIncomingItems", "options": {}}),
], liga(
    ("Disparar", "Listar resultados"),
    ("Disparar por webhook", "Listar resultados"),
    ("Listar resultados", "Extrair"),
    ("Extrair", "Progresso"),
    ("Extrair", "Grade"),
    ("Progresso", "Juntar painel", 0, 0),
    ("Grade", "Juntar painel", 0, 1),
    ("Juntar painel", "Responder"),
), ativo=True)

json.dump(painel, open("painel.json", "w"), ensure_ascii=False, indent=2)
print("painel.json:", len(painel["nodes"]), "nos")
