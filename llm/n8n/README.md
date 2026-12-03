# O painel das Fases I a N: o n8n conduzindo as duas rotas

Até a Fase H a medição era `sh medir.sh` no master e o resultado era log de
texto. Serviu para infraestrutura. **Não serve para qualidade**, por uma razão
simples: qualidade exige guardar a *resposta inteira* de cada modelo a cada
pergunta, para conferir depois — e log de texto perde isso.

Daqui em diante o n8n é quem conduz. E, com as duas rotas de produto, ele
passou a ter um papel que não é só de painel: **é ele que implementa a
diferença entre esperar e enfileirar.**

## As duas rotas

| | **síncrona** | **assíncrona** |
| :--- | :--- | :--- |
| cenário | chatbot: pergunta curta | triagem de comentário de rede social ou e-mail |
| entrada | `POST /webhook/chat` | `POST /webhook/triagem` |
| resposta ao cliente | a resposta do modelo, na mesma requisição | `202` com `{id, posicao_na_fila}` |
| timeout do nó HTTP | **60 s** | **600 s** |
| quem espera | o usuário | ninguém |
| relógio por item | 16 s (`Qwen3-1.7B`) | 1 min 43 s (`Qwen3-30B-A3B` TP) |

**O timeout é por rota, e isso não é detalhe.** Numa rota em que alguém espera,
600 s de timeout é esperar por nada: 60 s já é três vezes o pior caso medido e
devolve o erro enquanto a pessoa ainda está na tela. Na rota assíncrona o pior
caso medido é 5 min 39 s (`gpt-oss-120b` em uma página), então 600 s dá margem
real — e, mais importante, **faz a falha falhar rápido**: com
`EXECUTIONS_TIMEOUT=3600` e um rank morto, o nó ficaria pendurado uma hora por
item, que é justamente o que a Fase N precisa medir e não sofrer.

## O papel do n8n, em três verbos — e um que não é dele

- **dispara** uma pergunta por vez, na ordem definida pelo arquivo de perguntas;
- **grava** a resposta completa e as métricas, um arquivo por resposta;
- **mostra** o progresso no canvas, sem ninguém abrir SSH.

**Não gera carga simultânea.** O n8n executa em fila com um worker; 30
requisições "ao mesmo tempo" disparadas por ele sairiam serializadas e a
medição da Fase L seria falsa. Quem gera carga continua sendo
[`concorrencia.sh`](../concorrencia.sh).

**Não mede TTFT por conta própria.** O nó HTTP Request só vê o corpo completo
da resposta, nunca o primeiro token. Por isso ele não fala com o motor: fala
com o LangGraph, que é o único caminho instrumentado token a token deste
projeto, e que já devolve `ttft_s`, `ttfa_s`, `tps`, `tokens` e
`tokens_raciocinio`.

## O caminho, e por que são dois LangGraph

```
n8n  ──> langgraph-rapido  (MOTOR_BASE_URL=http://motor-rapido:8080/v1)  ──> 4 réplicas Qwen3-1.7B
     └─> langgraph-esperto (MOTOR_BASE_URL=http://motor-esperto:8080/v1) ──> Qwen3-30B-A3B TP
```

O `/run` do LangGraph tem **destino fixo** em `MOTOR_BASE_URL`, lido do
ambiente no start. Três saídas possíveis:

| alternativa | por que foi recusada / aceita |
| :--- | :--- |
| nó HTTP do n8n falando direto com cada motor | **recusada**: perde o TTFT, que é o indicador que decide a rota síncrona |
| mudar o LangGraph para aceitar destino no corpo do pedido | **recusada por ora**: mexe no único caminho que produziu as 103 medições anteriores, e quebraria a comparabilidade |
| **duas instâncias do LangGraph, uma por motor** | **aceita**: mesmo código, mesma instrumentação, zero mudança no caminho medido. Custa dois pods de 3 m de CPU e 132 MiB no node5, medidos na Fase H |

**Quem decide o quê.** O n8n decide o **modo de entrega** — a escolha entre
esperar e enfileirar tem de acontecer no ponto de entrada, antes de o trabalho
começar. O LangGraph decide o **motor**, com o nó `classificar` que já existe:
`len(prompt) < 200`. Esse classificador tinha ficado inútil no desenho em que
toda pergunta tinha uma página; com as duas rotas ele volta a funcionar, porque
os tamanhos são ~250 e ~2.600 caracteres, e o limiar de 200 está no lugar certo.

## Onde as coisas ficam no disco

```
/models/n8n/bateria/     perguntas.json e os anexos, copiados do repositorio
/models/n8n/fila/        tarefas pendentes da rota assincrona: <id>.json
/models/n8n/resultados/  <fase>/<pergunta_id>-<motor>.json
```

Tudo **dentro de `/models/n8n`**, e isso não é gosto: o `initContainer` do
[`fase2/30-n8n.yaml`](../fase2/30-n8n.yaml) faz `chown 1000:1000` só em
`/models/n8n`, e o resto de `/models` é de `root`. O n8n roda como uid 1000 e
**falharia ao gravar em `/models/resultados`**.

**Um arquivo por resposta, não um `jsonl` em append**, por duas razões: o nó
Read/Write Files from Disk **sobrescreve**, não anexa; e com um arquivo por
resposta a bateria fica **retomável** — o fluxo pula a pergunta cujo arquivo já
existe, que é a mesma propriedade que a [fila](../fila/README.md) tem, e pela
mesma razão: o lab expira sozinho e já custou uma bateria pela metade.

O `jsonl` consolidado é **derivado**, escrito por
[`../faseI/avaliar.py`](../faseI/avaliar.py), que também calcula os
indicadores.

### O esquema de cada resultado

```json
{
  "fase": "I",
  "pergunta_id": "pag-04",
  "rota": "assincrona",
  "anexo": "anexos/email-recebido.md",
  "motor": "esperto",
  "modelo": "Qwen3-30B-A3B",
  "topologia": "TP (distributed-llama), 4 nos",

  "resposta": "<texto completo, sem corte>",
  "raciocinio": "",

  "prompt_tokens": 651,
  "ttft_s": 72.2,
  "tps": 4.93,
  "tokens": 148,
  "tokens_raciocinio": 0,

  "relogio_s": 102.6,
  "enfileirado_em": "2026-11-30T14:02:11-03:00",
  "iniciado_em": "2026-11-30T14:02:12-03:00",
  "erro": null
}
```

As métricas do meio vêm do LangGraph. O `relogio_s` é do **próprio n8n**, de
ponta a ponta: `relogio_s − (ttft_s + tokens/tps)` é o indicador **V5**, o
custo da camada, que o plano previa em menos de 100 ms e que agora fica medido.
Na rota assíncrona, `enfileirado_em` até `iniciado_em` é o **V8, lead time** —
o que o usuário de verdade espera, e que não aparece em nenhuma métrica do
motor.

`tokens_raciocinio` é **guarda, não indicador**: tem de ser zero. Se não for, o
`/no_think` falhou e aquela linha mediu raciocínio invisível, não prefill — foi
o erro que fez a Fase 2 medir 36 s onde o prefill real era 1,06 s.

## Os fluxos, nó por nó

### 1. `chat-sincrono` — a rota que responde na hora

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Entrada` | Webhook `POST /chat`, **Respond: Using Respond to Webhook node** | recebe `{pergunta}` |
| `Chamar rapido` | HTTP Request | `POST http://langgraph-rapido:8000/run`, **timeout 60000 ms** |
| `Gravar` | Read/Write Files from Disk | o JSON do esquema acima |
| `Responder` | Respond to Webhook | devolve `{resposta, ttft_s, relogio_s}` |

### 2. `triagem-assincrona` — a rota que enfileira

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Entrada` | Webhook `POST /triagem` | recebe `{texto}` ou o anexo |
| `Enfileirar` | Code + Read/Write Files | grava `/models/n8n/fila/<id>.json` com `enfileirado_em` |
| `Responder 202` | Respond to Webhook | `{id, posicao_na_fila}` — **a posição é o requisito que a Fase L previu**: quem espera sem saber que está numa fila conclui que o sistema travou |

### 3. `triagem-consumidor` — o que esvazia a fila

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `A cada minuto` | Schedule Trigger | o motor faz um item por vez; não há o que ganhar disparando mais |
| `Pegar a mais antiga` | Read/Write Files + Code | FIFO, e **pula tarefa cujo resultado já existe** |
| `Chamar esperto` | HTTP Request | `POST http://langgraph-esperto:8000/run`, **timeout 600000 ms** |
| `Gravar resultado` | Read/Write Files from Disk | o JSON, com `enfileirado_em` preservado para o lead time |
| `Remover da fila` | Code | só depois de gravar: se o motor morrer, a tarefa fica pendente e é retomada — é a previsão de resiliência da Fase N |

### 4. `bateria` — o que mede  ·  **a construir**

> **Estado em 02/12:** especificado, nunca construído. As sete baterias de
> 30/11 rodaram por `bateria.sh`, por ssh no master — **o n8n não conduziu
> nenhuma medição**. Este é o fluxo que fecha esse buraco.

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Disparar` | Manual / Schedule Trigger | manual no desenvolvimento, agendado para a bateria |
| `Ler perguntas` | Read/Write Files from Disk | `perguntas.json` de `/models/n8n/bateria/` |
| `Expandir` | Code (Python) | produto perguntas × motores, **agrupado por anexo** (Fase J: agrupar é relógio de graça, e a comparação com a embaralhada é o experimento) |
| `Já respondida?` | Code + If | pula se o arquivo de saída existe — a bateria tem de ser **retomável**, porque o lab expira sozinho e já custou uma bateria pela metade |
| `Uma por vez` | Loop Over Items, **batch = 1** | serial de propósito: medir uma coisa por vez é a regra do projeto |
| `Chamar motor` | HTTP Request | **`POST http://langgraph:8000/run`, corpo `{prompt, motor}`** |
| `Gravar` | Read/Write Files from Disk | um arquivo por resposta |
| `Resumo` | Code (Python) | respondidas, falhas e relógio acumulado, para o canvas |

> **O que mudou neste fluxo em 02/12.** Antes o nó `Chamar motor` tinha de
> montar a URL (`langgraph-{{ $json.motor }}`), porque cada motor tinha um
> LangGraph próprio. Com o motor indo **no corpo do pedido**, a URL é uma só
> e os seis motores passam a existir para o n8n — incluindo `4b`, `14b`,
> `20b` e `teto`, que antes ele simplesmente não enxergava.

**O que este fluxo NÃO deve fazer:** calcular indicador. Quem calcula é o
`avaliar.py`. Duas implementações do mesmo cálculo, uma em Python e outra em
Code node, divergem — é questão de tempo. O fluxo grava a resposta crua e o
relógio; o resto é derivado.

### 5. `comparar` — o contraste do RAG, lado a lado  ·  **a construir**

O resultado mais forte do projeto: a **mesma pergunta** respondida errada sem
busca e certa com busca. Hoje isso roda por script e some num terminal.

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Entrada` | Webhook `POST /comparar` ou Manual | recebe `{pergunta}` |
| `Dois caminhos` | Code (Python) | emite **dois** itens: `{caminho: "direto", url: "http://langgraph:8000/run", motor: "rapido"}` e `{caminho: "rag", url: "http://langgraph-rag:8000/run"}` |
| `Um por vez` | Loop Over Items, **batch = 1** | ver o aviso abaixo |
| `Chamar` | HTTP Request | `POST {{ $json.url }}`, corpo `{prompt, motor}` |
| `Juntar` | Merge (combine by position) | emparelha as duas respostas |
| `Mostrar` | Code (Python) | monta a tabela de duas colunas para o canvas |
| `Gravar` | Read/Write Files from Disk | um arquivo por caminho, no esquema de sempre |

> **O `batch = 1` aqui não é estilo, é a medição.** Os dois caminhos batem no
> **mesmo cluster**: disparados em paralelo, competem por CPU e os dois
> relógios saem errados — e errados para mais, que é o jeito que não se
> percebe. Em série, cada um mede o que mediria sozinho.

A pergunta de demonstração é a do `sin-05` / `rag-01`: *"qual é o prazo de
devolução da Loja Aurora?"*. Sem busca, o `1.7B` inventa "14 dias" e o
`gpt-oss-120b` inventa "30 dias corridos com embalagem original"; com busca,
o `1.7B` responde **21 dias**, que é o que o corpus diz.

### 6. `painel` — ler os resultados sem ssh  ·  **a construir**

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Disparar` | Manual Trigger | |
| `Listar resultados` | Read/Write Files from Disk | glob em `/models/n8n/resultados/**`, **com `alwaysOutputData`** |
| `Extrair` | Extract from File | um item por arquivo |
| `Progresso` | Code (Python) | respondidas, faltando, relógio acumulado, erros **por classe** |
| `Grade` | Code (Python) | lê o `resultados.csv` que o `avaliar.py` escreveu e mostra a grade pergunta × motor |

**Por que o `painel` lê o CSV em vez de recalcular.** O `avaliar.py` é o único
lugar onde indicador é calculado, e ele já escreve `resultados.csv`. Um Code
node que recalculasse daria uma segunda implementação para divergir da
primeira — e foi recalculando à mão que este projeto já produziu cinco
defeitos de comparador. O painel **mostra**; o `avaliar.py` **calcula**.

> **Pendência conhecida no `chat-sincrono`.** O nó `Gravar` está na
> especificação (seção 1) e **não está no export**: a rota síncrona responde
> e não grava resultado nenhum. Tem de entrar antes do `Responder`, com o
> mesmo esquema dos outros, senão a rota que o aluno mais usa é a única que
> não deixa rastro.

## Versionar e importar

O JSON dos fluxos é **exportado da instância que rodou**, não escrito à mão:

```bash
kubectl -n llm exec deploy/n8n -c n8n -- \
  n8n export:workflow --all --separate --output=/models/n8n/fluxos
kubectl -n llm cp llm/n8n:/models/n8n/fluxos ./faseK/fluxos
```

e volta com

```bash
kubectl -n llm exec deploy/n8n -c n8n -- \
  n8n import:workflow --separate --input=/models/n8n/fluxos
```

Fluxo escrito à mão em JSON não é verificável — não há como saber se importa
sem importar. Então o que entra no repositório é o export do que de fato
rodou, e a especificação de nós acima é o que permite reconstruí-lo.

## O que o n8n 2.x exige, e que custou uma sessão inteira descobrir

Tudo abaixo foi verificado **dentro do container**, lendo o código e os
arquivos de configuração da própria imagem — não por tentativa e erro no
escuro, e não copiado de blog. Está aqui porque nada disso aparece nos
exemplos de `docker-compose` que circulam.

### 1. Code em Python exige um sidecar

Na imagem `n8nio/n8n:2.50.3` **não há Pyodide e não há `python` no PATH**. O
único runner instalado é o `js-task-runner`, e tanto `language: python` quanto
`pythonNative` passam pelo `PythonTaskRunnerSandbox`, que encaminha o script
para um runner **externo** — o nó `Code` carrega até um arquivo de erro
chamado `python-runner-unavailable.error.js`. O sidecar
`n8nio/runners:<mesma versão>` resolve, e o log confirma com
`Registered runner "Python Task Runner"`.

### 2. O launcher DESCARTA a lista de imports vinda do ambiente

`/etc/n8n-task-runners.json` traz um `env-overrides` que zera
`N8N_RUNNERS_STDLIB_ALLOW`. Definir a variável no container **não tem efeito**:
o sintoma é `Security violations detected` num simples `import time`. A lista
tem de entrar por um ConfigMap que substitui esse arquivo.

### 3. `N8N_RESTRICT_FILE_ACCESS_TO` **não é vazio por padrão**

Esta é a que mais engana. No `SecurityConfig` do 2.x:

```js
this.restrictFileAccessTo = '~/.n8n-files'
this.blockFilePatterns   = '(?:^|/)\.git(?:/|$)'
```

Ou seja, os nós de arquivo só enxergam `~/.n8n-files` e **todo o resto dá
`Access to the file is not allowed.`** Trocar a fila de pasta não resolve;
é preciso **nomear** a árvore permitida. Deixar a variável vazia liberaria o
sistema de arquivos inteiro aos fluxos, então aqui vai só `/models/rotas` — e
`/models/n8n`, onde moram o SQLite e as credenciais do próprio n8n, fica de
fora de propósito.

### 4. Nó de leitura com glob vazio **interrompe o ramo**

Um `readWriteFile` em modo read cujo glob não casa com nada devolve zero itens,
e o n8n para o ramo ali — nenhum nó seguinte executa, o webhook responde 200
com corpo vazio e não há erro em lugar nenhum. Fila vazia é o estado da
**primeira** requisição, então sem `alwaysOutputData: true` o fluxo nunca
funcionaria na estreia.

### 5. Publicar não é `update:workflow`

O CLI do 2.x tem `publish:workflow` e `unpublish:workflow`; `update:workflow`
está **deprecado** e sai com código 1 mesmo quando funciona. Não existe
`delete:workflow`: para apagar é preciso **arquivar e depois** `DELETE` pela
API REST. E um fluxo arquivado **não pode ser publicado** — a mensagem é
`Cannot activate an archived workflow`, e `import:workflow` atualiza o fluxo
arquivado sem desarquivá-lo.

### 6. O webhook registra de forma assíncrona

Depois de publicar, o n8n diz `A running n8n applies this change shortly`.
Disparar no mesmo segundo dá 404 de webhook não registrado. Esperar o campo
`active` virar `true` **não basta**: o registro vem depois dele.

### 7. `import:workflow` cria em vez de atualizar

Sem um campo `id` no JSON, cada importação **cria um fluxo novo**. Três
importações deixaram dez fluxos no banco. Os JSON deste projeto têm `id` fixo
por isso.

### 8. O sandbox do Python injeta **só `_items`**, e tira builtins

Resolvido com uma sonda que testou 15 nomes um a um — necessária porque
`globals()` **não está definido** e não há como listar o ambiente de dentro.
O resultado:

```
EXISTEM : _items
faltam  : _input, items, _json, _node, _now, _today, _workflow,
          _execution, _env, _vars, _runIndex, _prevNode, _jmespath, _
```

Também não existem **`hasattr`** nem **`getattr`** — o sintoma é um
`name 'hasattr' is not defined` que vem do seu próprio código, não do n8n.
Escreva tudo por acesso direto dentro de `try/except`.

E os itens de `_items` são **`dict` simples, não objetos**: `item.json` dá
`'dict' object has no attribute 'json'`. O acesso é `item["json"]` e
`item["binary"]` — ao contrário do JavaScript, onde `item.json` funciona. Vale
para os exemplos da documentação, que são quase todos em JS.

**A consequência de desenho é a que mais importa: não há `_('Nó')`.** O Code em
Python enxerga **apenas o nó imediatamente anterior**. Nos fluxos deste
projeto isso mudou duas coisas:

- na `triagem-assincrona`, o nó que listava a fila **saiu**: para contar a
  posição *e* ler o corpo do webhook no mesmo Code seria preciso juntar dois
  ramos. A posição passou a ser responsabilidade do consumidor, que já lista a
  fila de qualquer forma;
- na `triagem-consumidor`, entrou um nó **Merge** (`Juntar`), porque o
  `Montar resultado` precisa da tarefa *e* da resposta do motor ao mesmo
  tempo. Com o Merge, `_items[0]` é a tarefa e `_items[1]` é a resposta.

Em JavaScript nada disso é necessário — `$('Nó')` existe. É o preço de ter os
nós em Python, e está pago de propósito.

## Duas armadilhas já conhecidas desta camada

- **O estado do n8n é SQLite em `hostPath` do node5.** `strategy: Recreate` e
  uma réplica só: duas réplicas corromperiam o arquivo. Isso também quer dizer
  que **os fluxos não sobrevivem a `destruir.sh`**, só ao stop/start do lab —
  daí exportar para o repositório.
- **O dono da instância é definido por ambiente** e volta ao valor do manifesto
  a cada start do pod. Trocar a senha pela UI não persiste. É proposital no lab
  (estado determinístico) e seria armadilha em produção. O NodePort **30678**
  fica alcançável pela internet enquanto o lab roda, com `admin`/`admin` — não
  é credencial para nada que importe.
