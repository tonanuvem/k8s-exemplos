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
/models/rotas/bateria/      bateria.json, a saida de "bateria.sh --montar"
/models/rotas/fila/         tarefas pendentes da rota assincrona: <id>.json
/models/rotas/resultados/
    assincrona/             o que o triagem-consumidor grava
    sincrona/               o que o chat-sincrono grava
    bateria/                <pergunta_id>-<motor>.json
    comparar/               <id>-<caminho>.json
```

Tudo **dentro de `/models/rotas`**, e isso não é gosto: é a árvore que
`N8N_RESTRICT_FILE_ACCESS_TO` libera. **`/models/n8n` fica de fora de
propósito** — é a pasta de estado do próprio n8n (`N8N_USER_FOLDER`), onde
moram o SQLite e as credenciais, e os fluxos não têm o que fazer lá. O
`initContainer` do [`fase2/30-n8n.yaml`](../fase2/30-n8n.yaml) faz
`chown 1000:1000` nas duas, porque o n8n roda como uid 1000 e `/models` é de
`root`.

> **Esta seção dizia `/models/n8n/...` e estava errada** — e o
> `bateria.sh --montar` imprimia a mesma dica errada. Quem seguisse qualquer
> uma das duas tomaria `Access to the file is not allowed`, porque é
> exatamente a pasta que a restrição exclui. Corrigido em 03/12, junto com a
> construção dos fluxos 4 a 6.

E **cada subpasta de `resultados/` tem de existir antes**: o nó Read/Write
Files grava com o caminho pronto e **não cria diretório pai**. Faltavam
`sincrona`, `bateria` e `comparar` no `initContainer` — três dos quatro
fluxos gravariam em pasta inexistente.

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
| `Enfileirar` | Code + Read/Write Files | grava `/models/rotas/fila/<id>.json` com `enfileirado_em` |
| `Responder 202` | Respond to Webhook | `{id, posicao_na_fila}` — **a posição é o requisito que a Fase L previu**: quem espera sem saber que está numa fila conclui que o sistema travou |

### 3. `triagem-consumidor` — o que esvazia a fila

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `A cada minuto` | Schedule Trigger | o motor faz um item por vez; não há o que ganhar disparando mais |
| `Pegar a mais antiga` | Read/Write Files + Code | FIFO, e **pula tarefa cujo resultado já existe** |
| `Chamar esperto` | HTTP Request | `POST http://langgraph-esperto:8000/run`, **timeout 600000 ms** |
| `Gravar resultado` | Read/Write Files from Disk | o JSON, com `enfileirado_em` preservado para o lead time |
| `Remover da fila` | Code | só depois de gravar: se o motor morrer, a tarefa fica pendente e é retomada — é a previsão de resiliência da Fase N |

### 4. `bateria` — o que mede  ·  **construído e medido em 03/12**

Antes deste fluxo, **o n8n não havia conduzido nenhuma medição**: as sete
baterias de 30/11 e as de 03/12 rodaram por `bateria.sh`, por ssh no master.

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Disparar` | Manual Trigger | para o canvas |
| `Disparar por webhook` | Webhook `POST /bateria`, **Respond: Immediately** | o disparo operável: `n8n execute --id=` **não funciona** dentro do container (pitfall 10), e a bateria leva dezenas de minutos, que nenhum cliente HTTP espera |
| `Ler bateria` | Read/Write Files | `bateria.json` de `/models/rotas/bateria/` — a saída de `bateria.sh --montar`, **não** o `perguntas.json` |
| `Extrair bateria` | Extract from File | |
| `Expandir` | Code (Python) | um item por (pergunta, motor), e **reescreve o caminho de saída**: o `--montar` aponta para o home do master, onde o n8n não pode gravar |
| `Listar feitos` | Read/Write Files, `alwaysOutputData` | o que já existe |
| `Juntar listas` | Merge | porque o Code em Python não alcança nó anterior |
| `Filtrar pendentes` | Code (Python) | pula pergunta cujo arquivo já existe — **retomável**, que é o que salva a medição quando o lab expira no meio |
| `Uma por vez` | Loop Over Items, **batch = 1** | serial de propósito |
| `Marcar t0` | Set | crava o relógio **antes** da chamada; alimenta a chamada *e* o Merge |
| `Chamar motor` | HTTP Request | `POST http://langgraph:8000/run`, corpo `{prompt, motor}`, `neverError`, timeout 30 min |
| `Juntar item` | Merge | `_items[0]` = item com t0, `_items[1]` = resposta |
| `Montar resultado` | Code (Python) | o JSON do esquema |
| `Gravar para arquivo` + `Gravar` | convertToFile + Read/Write Files | **em série, antes de voltar ao laço** (pitfall 12) |
| `Reler resultados` → `Extrair resumo` → `Resumo` | Read + Extract + Code | respondidas, falhas por classe, relógio |

**Por que a entrada é o `bateria.json` e não o `perguntas.json`.** Montar o
prompt — ler o anexo, concatenar, resolver o formato, pôr o `/no_think` no
**fim** — é trabalho de script. Em nós de Code, o prompt exato que foi enviado
ficaria escondido dentro do SQLite do n8n, e o prompt é a parte mais
importante da medição.

**O que este fluxo NÃO faz:** calcular indicador. Quem calcula é o
`avaliar.py`. Duas implementações do mesmo cálculo divergem — é questão de
tempo, e este projeto já produziu cinco defeitos de comparador recalculando à
mão. O fluxo grava a resposta crua e o relógio.

**Medido:** 2 itens (`sin-01`, `sin-02`) no `1.7B` em menos de 15 s, com
`cached_tokens` 38 e 36 e relógio 0,75 s e 0,96 s. O `sin-01` respondeu "12"
(certo) e o `sin-02` respondeu "30 minutos." para "quantos minutos tem uma
hora e meia?" — **errado**, e consistente com o Q1 de 0,33 do `1.7B`. O fluxo
registrou o erro de conteúdo como resposta normal, que é o correto: quem julga
é o `avaliar.py`.

### 5. `comparar` — o contraste do RAG, lado a lado  ·  **construído e medido em 03/12**

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Entrada` | Webhook `POST /comparar` | recebe `{pergunta}` |
| `Dois caminhos` | Code (Python) | dois itens: `direto` e `rag` |
| `Um por vez` | Loop Over Items, **batch = 1** | ver o aviso abaixo |
| `Marcar t0` → `Chamar` → `Juntar item` → `Montar resultado` | Set + HTTP + Merge + Code | igual à bateria |
| `Gravar para arquivo` + `Gravar` | | em série, antes de voltar ao laço |
| `Reler comparação` → `Extrair comparação` → `Mostrar` | Read + Extract + Code | a tabela de duas colunas |
| `Responder` | Respond to Webhook | devolve a tabela |

> **O `batch = 1` aqui não é estilo, é a medição.** Os dois caminhos batem no
> **mesmo cluster**: disparados em paralelo, competem por CPU e os dois
> relógios saem errados — e errados para mais, que é o jeito que não se
> percebe. Em série, cada um mede o que mediria sozinho.

**`motor_api` e `motor` são campos diferentes de propósito.** O primeiro vai
no corpo do pedido (vazio para o RAG, que não escolhe motor); o segundo vai no
registro. Gravar motor vazio **tira a linha do RAG da grade do painel**, que
exige pergunta E motor — medido: a grade saiu com 6 linhas para 7 resultados,
e a que faltava era justamente a do RAG.

**Medido**, com a pergunta do `sin-05` / `rag-01`:

```
PERGUNTA: qual e o prazo de devolucao da Loja Aurora?

SEM BUSCA (qwen3-1.7b):
  O prazo de devolução da Loja Aurora é de 14 dias após a recepção do produto.

COM BUSCA (qwen3-1.7b + RAG):
  O prazo de devolução da Loja Aurora é de 21 dias corridos contados da data
  de entrega.
```

O `1.7B` inventou **14 dias**, exatamente o número que este README já
registrava como a invenção dele; com busca, respondeu **21 dias**, que é o que
o corpus diz. E o preço do RAG fica medido no mesmo registro: **37 → 227**
tokens de prompt, **4,73 → 11,08 s** de relógio. Na segunda chamada o RAG caiu
para 4,31 s — cache de prefixo, o mesmo efeito que a Fase J mede.

### 6. `painel` — ler os resultados sem ssh  ·  **construído e medido em 03/12**

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Disparar` | Manual Trigger | |
| `Disparar por webhook` | Webhook `POST /painel`, **Respond: Using Respond node** | o painel é rápido e o valor dele é justamente devolver os números |
| `Listar resultados` | Read/Write Files, glob `/models/rotas/resultados/**/*.json`, **`alwaysOutputData`** | |
| `Extrair` | Extract from File | |
| `Progresso` | Code (Python) | respondidas, faltando, relógio, erros **por classe**, e a **guarda** de raciocínio vazado |
| `Grade` | Code (Python) | grade pergunta × motor |
| `Juntar painel` | Merge | sem ele, `Progresso` e `Grade` são duas folhas paralelas e o webhook não sabe qual devolver |
| `Responder` | Respond to Webhook | as duas visões num corpo só |

**Por que a `Grade` mostra relógio e não nota.** O `avaliar.py` é o único
lugar onde indicador é calculado. Um Code node que recalculasse daria uma
segunda implementação para divergir da primeira. Presença e relógio por
(pergunta, motor) são **progresso**, não qualidade: o painel **mostra**, o
`avaliar.py` **calcula**. O próprio corpo da resposta diz isso, no campo
`aviso`.

**Medido:** 11 resultados dos quatro fluxos, com `por_motor`
`{esperto: 1, rapido: 7, rag: 2, '': 1}`, um erro bem classificado
(`sem resposta do motor`, do `motor-esperto` que não está no cluster) e a
guarda de raciocínio vazado em **0**.

> **A pendência do `chat-sincrono` foi fechada.** O nó `Gravar` estava na
> especificação (seção 1) e não estava no export: a rota síncrona respondia e
> **não gravava resultado nenhum** — a rota que o aluno mais usa era a única
> que não deixava rastro. Entraram **três** nós, não um: o Set `Inicio` crava
> o `t0` antes da chamada, o `Juntar` entrega t0 e resposta ao Code (que em
> Python não alcança nó anterior), e o `Responder` passou a ler do
> `Montar resultado` por expressão — antes devolvia `allIncomingItems`, que
> depois do `Gravar` seria o item de **arquivo**, não o JSON.
>
> Medido: `POST /webhook/chat` devolve
> `{"resposta": "...", "ttft_s": 1.065, "relogio_s": 19.42}` e grava
> `/models/rotas/resultados/sincrona/chat-<timestamp>-rapido.json`.

### Como os fluxos são construídos

Os JSON em [`../rotas/fluxos/`](../rotas/fluxos/) são **export da instância
que rodou**. O que os gera está em [`construir/`](construir/):

```bash
cd llm/n8n/construir
python3 gerar.py      # escreve os 4 JSON
python3 validar.py    # recusa o que o sandbox deste lab não aceita
```

O `validar.py` não é enfeite: cada regra dele corresponde a um defeito que
custou um ciclo de import-publicar-reiniciar-testar. Ele recusa Code que não
seja Python, `import` fora de `json,time,datetime,math,re`, uso de `hasattr`,
`getattr` ou `globals`, `item.json` em vez de `item["json"]`, nó de leitura
sem `alwaysOutputData`, caminho fora de `/models/rotas`, webhook sem
`webhookId`, fluxo sem `id` fixo, conexão para nó inexistente — e a regra de
ordenação do pitfall 12.
## Versionar e importar

O JSON dos fluxos é **exportado da instância que rodou**, não escrito à mão:

```bash
P=$(kubectl -n llm get pod -l app=n8n -o name | cut -d/ -f2)
kubectl -n llm exec $P -c n8n -- \
  n8n export:workflow --all --separate --output=/models/rotas/fluxos-export
kubectl -n llm cp llm/$P:/models/rotas/fluxos-export ./rotas/fluxos
```

e volta com

```bash
kubectl -n llm exec $P -c n8n -- \
  n8n import:workflow --separate --input=/models/rotas/fluxos-import
```

**Depois de importar, republique TODOS** (pitfall 13) e reinicie o pod
(pitfall 11):

```bash
for id in rotaChatSincrono rotaComparar rotaBateria rotaPainel rotaTriagemEntra rotaTriagemCons1; do
  kubectl -n llm exec $P -c n8n -- n8n publish:workflow --id=$id
done
kubectl -n llm rollout restart deploy/n8n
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

### 9. Webhook sem `webhookId` responde 404, e nada acusa

A mais cara desta sessão. O fluxo fica `active: true`, o `versionId` igual ao
`activeVersionId`, o log diz `Processed 4 published workflows` — e o `POST`
devolve `404 "webhook not registered"`. Nenhuma mensagem menciona o campo.

Descoberto por comparação: o `triagem-assincrona`, export da própria
instância, responde 200 e tem `"webhookId": "rota-assincrona-triagem"` no nó.
Fluxo escrito à mão não tem o campo, porque quem o gera é a UI.

O id tem de ser **estável**: se mudar, a URL de produção muda com ele.

### 10. `n8n execute --id=` não roda dentro do container

`Task Broker's port 5679 is already in use` — a instância em execução já o
ocupa. Ou seja: **disparo manual não é operável sem a UI**. Os fluxos 4 e 6
ganharam um gatilho de webhook ao lado do Manual Trigger por isso, não por
gosto.

### 11. Publicar não basta: o pod tem de reiniciar

O CLI diz `A running n8n applies this change shortly`, e no 2.50.3 **não
aplica**: o webhook segue 404 e o índice continua com `0 published workflows`.
Depois do `rollout restart` o log vira `Processed 6 published workflows` e a
URL responde. A própria mensagem do CLI dá a saída: *"If n8n is stopped, it
applies the change when it starts."*

### 12. O caminho do arquivo e a ordem dos ramos

Três tentativas, e a primeira produziu o pior defeito possível: **um arquivo
com o nome de um item e o conteúdo de outro**, que passa por resultado válido.

1. `$('Montar resultado').first().json._arquivo` com o nó ramificando em
   "grava" e "volta ao laço": **o ramo que volta roda primeiro**. Quando o
   `Gravar` avaliou a expressão, o laço já havia avançado. Saiu
   `sin-02-rapido.json` com `"pergunta_id": "sin-01"` dentro.
2. `$binary.data.fileName`: o n8n **sanitiza** o `fileName` do binário para
   nome base. O caminho relativo resolveu fora de `/models/rotas` e foi
   recusado com `Access to the file is not allowed` — zero arquivo, e o erro
   **não aparece na resposta do webhook**, porque o ramo de gravação é folha.
3. `$json._arquivo` no nó de escrita: o `convertToFile` **não preserva** o
   json do item, só acrescenta o binário. A expressão virou `undefined` e o nó
   quebrou com `Cannot read properties of undefined (reading 'toString')` em
   `write.operation.ts:107`.

O que funciona é `$('Nó').first()` com a gravação **em série** antes de o laço
avançar — que é, não por acaso, exatamente como o `triagem-consumidor` já
fazia. A consequência é que o laço acumula itens de **arquivo**, então
`Resumo` e `Mostrar` passaram a ler do disco.

E `mode: "each"` no `convertToFile` **não é detalhe de gosto**: o padrão junta
todos os itens num arquivo só e grava um **array**, `[{...}]` em vez de
`{...}`. O `bateria.sh` grava objeto, e a razão de os dois existirem é que o
`avaliar.py` não distinga qual produziu o resultado — com array ele quebra.

### 13. `import:workflow` DESATIVA o que importa

Cada importação imprime `Deactivating workflow "<nome>"` para todo fluxo
publicado. Republicar só o que mudou deixa os outros 404: foi o que aconteceu
quando reimportei os seis e publiquei só o `comparar` — o `painel` parou de
responder. **Depois de qualquer importação, republique todos.**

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
