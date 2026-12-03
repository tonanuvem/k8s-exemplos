"""Pecas comuns dos fluxos do n8n deste projeto.

As restricoes abaixo nao sao estilo, sao o que o n8n 2.50.3 deste lab impoe --
cada uma esta documentada em llm/n8n/README.md com o sintoma que a revelou:

- Code e sempre PYTHON (regra do projeto). O sandbox injeta SO `_items`, os
  itens sao dict (`item["json"]`, nao `item.json`), nao existem `hasattr` nem
  `getattr`, e os imports permitidos sao json,time,datetime,math,re.
- Nao existe `_("No")` em Python: o Code ve APENAS o no imediatamente
  anterior. Onde um Code precisa de duas origens, entra um Merge e os itens
  chegam como _items[0] e _items[1].
- Nos de arquivo so enxergam /models/rotas (N8N_RESTRICT_FILE_ACCESS_TO).
- No de leitura com glob vazio INTERROMPE o ramo: alwaysOutputData sempre.
- Sem `id` fixo, import:workflow CRIA um fluxo novo a cada importacao.
"""

RAIZ = "/models/rotas"
BATERIA = RAIZ + "/bateria"
RESULT = RAIZ + "/resultados"

# Helper colado no topo de cada Code: acesso a dict sem getattr/hasattr.
PRELUDIO = '''# O sandbox do Python nao tem hasattr nem getattr: todo acesso vai em
# try/except. E os itens de _items sao dict simples, entao e item["json"].
def g(d, k, padrao=None):
    try:
        v = d[k]
    except Exception:
        return padrao
    if v is None:
        return padrao
    return v


def corpo(item):
    try:
        return item["json"]
    except Exception:
        return {}

'''


def code(nome, pos, script, **extra):
    n = {"parameters": {"language": "python", "pythonCode": PRELUDIO + script},
         "id": "n-" + nome.lower().replace(" ", "-"),
         "name": nome, "type": "n8n-nodes-base.code",
         "typeVersion": 2, "position": pos}
    n.update(extra)
    return n


def no(nome, tipo, versao, pos, params, **extra):
    n = {"parameters": params, "id": "n-" + nome.lower().replace(" ", "-"),
         "name": nome, "type": "n8n-nodes-base." + tipo,
         "typeVersion": versao, "position": pos}
    n.update(extra)
    return n


def webhook(nome, pos, caminho, ident):
    """Webhook de producao.

    O `webhookId` NAO e decorativo: sem ele o fluxo fica active=true, com
    versionId igual ao activeVersionId, o n8n registra "4 published workflows"
    no indice -- e o POST devolve 404 "webhook not registered". Descoberto
    comparando com o export do triagem-assincrona, que responde 200 e tem o
    campo. O id tem de ser estavel, senao cada reimportacao muda a URL.
    """
    return no(nome, "webhook", 2, pos,
              {"httpMethod": "POST", "path": caminho,
               "responseMode": "responseNode", "options": {}},
              webhookId=ident)


def webhook_dispara(nome, pos, caminho, ident):
    """Gatilho por webhook que responde 200 NA HORA e segue executando.

    Existe porque o disparo manual nao e operavel fora da UI: dentro do
    container, `n8n execute --id=...` morre com "Task Broker's port 5679 is
    already in use" -- a instancia em execucao ja o ocupa. Sem este no, a
    bateria so sairia por clique.

    responseMode "onReceived": a bateria inteira leva dezenas de minutos e
    nenhum cliente HTTP espera isso. Quem quer o resultado le o painel.
    """
    return no(nome, "webhook", 2, pos,
              {"httpMethod": "POST", "path": caminho,
               "responseMode": "onReceived", "options": {}},
              webhookId=ident)


def ler(nome, pos, glob):
    """Leitura de arquivo. alwaysOutputData porque glob vazio mata o ramo."""
    return no(nome, "readWriteFile", 1, pos,
              {"operation": "read", "fileSelector": glob, "options": {}},
              alwaysOutputData=True)


def extrair(nome, pos, chave="conteudo"):
    return no(nome, "extractFromFile", 1, pos,
              {"operation": "fromJson", "destinationKey": chave, "options": {}})


def marcar_t0(nome, pos):
    """Crava o t0 do relogio de ponta a ponta.

    Precisa ser um no SEPARADO, e nao o proprio Code que monta o resultado:
    o relogio tem de comecar ANTES da chamada HTTP, e o Code que monta o
    resultado roda DEPOIS dela. O Set alimenta a chamada E o Merge, entao o
    Code recebe o t0 como _items[0].
    """
    return no(nome, "set", 3.4, pos, {
        "mode": "manual",
        "includeOtherFields": True,
        "assignments": {"assignments": [
            {"id": "t0", "name": "t0_ms", "type": "number",
             "value": "={{ Date.now() }}"}]},
        "options": {}})


def chamar(nome, pos, url, corpo_json, timeout=1800000):
    """HTTP Request para o LangGraph.

    neverError: a falha do motor tem de virar DADO (um resultado com "erro"),
    nao abortar a bateria -- senao um motor que cai no item 7 joga os outros
    13 fora. Mesma razao do bateria.sh registrar erro em vez de sair.

    timeout de 30 min: o default do no e 300 s e o motor de teto tem item de
    uma pagina previsto em 5 min 39 s. Ja derrubou medicao legitima.
    """
    return no(nome, "httpRequest", 4.2, pos, {
        "method": "POST", "url": url,
        "sendBody": True, "specifyBody": "json", "jsonBody": corpo_json,
        "options": {"timeout": timeout,
                    "response": {"response": {"neverError": True}}}})


def juntar(nome, pos):
    """Merge de 2 entradas: _items[0] = contexto, _items[1] = resposta.

    Existe porque o Code em Python nao alcanca no anterior. Em JavaScript
    bastaria $('No'); o preco de ter os Code em Python esta pago de proposito.
    """
    return no(nome, "merge", 3, pos, {"numberInputs": 2})


def gravar(prefixo, pos_conv, pos_grav, no_do_caminho):
    """Par convertToFile + readWriteFile.

    Um arquivo por resposta, e nao um jsonl em append: o no de escrita
    SOBRESCREVE, nao anexa -- e com um arquivo por resposta a bateria fica
    retomavel, que e o que salva a medicao quando o lab expira no meio.

    mode "each" NAO e detalhe de gosto. O padrao do convertToFile junta todos
    os itens num unico arquivo e grava um ARRAY: o arquivo sai [{...}] em vez
    de {...}. O bateria.sh grava objeto, e a razao de os dois existirem e que
    o avaliar.py nao distinga qual produziu o resultado -- com array ele
    quebra. Conferido lendo o arquivo gravado, nao presumido.

    O CAMINHO vem de $('No').first(), e o preco disso e que a GRAVACAO TEM DE
    VIR ANTES do retorno ao laco. Tres tentativas para achar isso:

    1. Com o no que monta o resultado ramificando em "grava" e "volta ao
       laco", o ramo que volta roda PRIMEIRO. Quando o Gravar avaliou a
       expressao, o laco ja havia avancado: saiu um arquivo chamado
       sin-02-rapido.json com pergunta_id "sin-01" dentro. Isso e pior que um
       erro, porque passa por resultado valido.
    2. $binary.data.fileName nao serve: o n8n sanitiza o fileName do binario
       para nome base. O caminho relativo resolveu fora de /models/rotas e foi
       recusado com "Access to the file is not allowed." -- zero arquivo, e o
       erro nao aparece na resposta do webhook porque o ramo e folha.
    3. $json._arquivo no no de escrita nao serve: o convertToFile NAO preserva
       o json do item, so acrescenta o binario. A expressao virou undefined e
       o no quebrou com "Cannot read properties of undefined (reading
       'toString')" em write.operation.ts:107.

    Logo: $('No').first() com a escrita EM SERIE antes do laco avancar --
    que e, nao por acaso, exatamente como o triagem-consumidor ja fazia.
    """
    return [
        no(prefixo + " para arquivo", "convertToFile", 1.1, pos_conv,
           {"operation": "toJson", "mode": "each",
            "options": {"format": True, "fileName": "resultado.json"}}),
        no(prefixo, "readWriteFile", 1, pos_grav,
           {"operation": "write",
            "fileName": "={{ $('%s').first().json._arquivo }}" % no_do_caminho,
            "dataPropertyName": "data", "options": {}}),
    ]


def fluxo(ident, nome, nodes, conexoes, ativo=False):
    return {
        "id": ident, "name": nome, "active": ativo, "isArchived": False,
        "nodes": nodes,
        "connections": conexoes,
        "settings": {"executionOrder": "v1"},
        "staticData": None, "meta": None, "pinData": {}, "tags": [],
        "versionId": None, "triggerCount": 0,
    }


def liga(*pares):
    """liga(("A","B"), ("B","C")) -> dict de connections, saida 0 -> entrada 0.

    Forma longa: ("A", "B", saida, entrada).
    """
    c = {}
    for p in pares:
        origem, destino = p[0], p[1]
        saida = p[2] if len(p) > 2 else 0
        entrada = p[3] if len(p) > 3 else 0
        ramos = c.setdefault(origem, {"main": []})["main"]
        while len(ramos) <= saida:
            ramos.append([])
        ramos[saida].append({"node": destino, "type": "main", "index": entrada})
    return c
