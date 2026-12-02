# O que a observabilidade de LLM "de mercado" tem, e o que vale trazer

Avaliação feita em 02/12/2026 a pedido, a partir da página de
[LLM observability da Elastic](https://www.elastic.co/docs/solutions/observability/applications/llm-observability).

## Primeiro, uma correção minha

Na primeira leitura eu escrevi aqui que *"aquela página não traz dashboards
nem lista de indicadores"*. **Estava errado.** Eu li o texto e tirei uma
captura só do topo; os indicadores estão nas **quatro imagens de dashboard**
que a página traz, e imagem não aparece em extração de texto. Reabri e li as
imagens em tamanho nativo. A lista está na seção seguinte, e ela mudou a
avaliação: tem pelo menos um painel que nós não temos e deveríamos ter.

O que continua valendo da leitura inicial: o texto afirma que os dashboards
são "out-of-the-box" por integração, e a tabela de provedores (Bedrock,
Anthropic, Azure OpenAI, Vertex AI, Microsoft Foundry, OpenAI) é de **APIs
hospedadas**.

## Os indicadores que estão nas imagens

**Dashboard do Azure OpenAI** — "performance e confiabilidade". A própria
página do dashboard lista o que ele contém: *request rates, error rates,
token usage, chat completion latency*.

| painel | o que mostra |
| :--- | :--- |
| Total requests · Total tokens · Total errors | três contadores grandes no topo |
| **Model usage** (rosca) | **a fatia do tráfego por modelo** — `gpt-4o-mini` 55,2% contra `gpt-4o` |
| Overall request rate — by model deployment | requisições no tempo, empilhadas por modelo |
| **Overall error rate — by response code** | erro no tempo, **separado por código** |
| **Token usage** | empilhado em **`Processed prompt`** e **`Generated completion`** |
| Chat completion latency — by model | eixo em **`Response time / ms`** |

Campos na tabela de logs: `azure.open_ai.processed_prompt_tokens.total`,
`azure.open_ai.generated_tokens.total`, `azure.open_ai.requests.total`,
`azure.open_ai.token_transaction.total`, `azure.dimensions.model_version`.

**Dashboard do GCP Vertex AI** — "custo e uso". Contém: *invocation rates,
error rates, token usage, model invocation latency, prediction metrics* e —
o que interessa — **resource utilization**, com dois painéis no rodapé:

| painel | o que mostra |
| :--- | :--- |
| **CPU utilization** | uso de CPU do nó, no mesmo eixo de tempo das métricas de LLM |
| **Memory usage** | memória do nó, idem |

### O que vale trazer dessas imagens

**1. CPU e memória do nó, no mesmo eixo de tempo das métricas de LLM.**
Este é o melhor achado das três páginas, e é constrangedor que venha de uma
imagem que eu quase não abri.

Num lab cuja premissa inteira é *inferência em CPU sem GPU*, não registrar CPU
é um buraco. E nós já **sabemos** o que o painel mostraria, porque a Fase H
observou de passagem: os ranks ficaram em **~300 m de CPU de 2 núcleos**
enquanto o `gpt-oss-120b` gerava a 1,94 tok/s. Ou seja: **120B de pesos, 12
vCPU somados, e o processador ocioso** — o gargalo é **banda de memória, não
cálculo**.

Essa é provavelmente a frase mais importante que o lab tem para ensinar sobre
inferência em CPU, e hoje ela está num parágrafo de um README, observada à
mão, sem número por item. Com CPU e memória gravados ao lado de cada resposta,
ela vira **gráfico**: o aluno vê a CPU parada enquanto o relógio corre.

E o custo é baixo: o `metrics-server` **já roda no cluster** (está no
`kube-system` desde a criação). Falta amostrar `kubectl top` por item e gravar
no mesmo JSON.

**2. A fatia de tráfego por modelo.** O painel "Model usage" mostra que 55,2%
foi para o `gpt-4o-mini`. Nós temos um roteador — o nó `classificar` do
LangGraph, que escolhe o motor por `len(prompt) < 200` — e **nunca registramos
como ele dividiu o tráfego**. Numa aula em que o roteador é justamente o
assunto, "quantos % foram para cada motor" é o indicador que prova que o
classificador faz alguma coisa. Hoje a gente afirma que ele funciona.

**3. Token usage empilhado em `Processed prompt` e `Generated completion`.**
Desde 30/11 temos os dois (`prompt_tokens` e `completion_tokens`). Empilhados
no mesmo gráfico, eles mostram visualmente a distinção central do projeto —
**prefill contra decode** — que hoje só aparece como duas colunas numa tabela.

**4. Erro por código**, e não por texto livre: é a mesma recomendação de
`error.type` que aparece adiante, agora com um desenho de painel por trás.

E aqui está o problema de fundo, antes de qualquer detalhe:

> **Todas as integrações da Elastic são para LLM hospedado como API de
> terceiro.** Bedrock, OpenAI, Azure, Vertex, Anthropic. Nenhuma delas vê um
> `llama.cpp` rodando em CPU num nó nosso. O caminho que serviria a este
> projeto é o outro que a página cita: **tracing via OpenTelemetry**, onde a
> aplicação é instrumentada e o provedor não importa.

Então o que vale avaliar não é o produto da Elastic — é o **padrão que ela
implementa**, as *GenAI semantic conventions* do OpenTelemetry. É onde estão
os nomes e as definições, e é delas que o resto deste documento trata.

## O alinhamento: o que já medimos, com o nome do padrão

Boa notícia, e não era garantida: **os indicadores centrais deste projeto
coincidem com os do padrão**, inclusive em decisões que tomamos sozinhos.

| nosso | OpenTelemetry GenAI | observação |
| :--- | :--- | :--- |
| `ttft_s` (V1) | `gen_ai.server.time_to_first_token` | mesma coisa, mesmo nome em espírito |
| `tps` (V3) | `gen_ai.server.time_per_output_token` | o padrão mede o inverso (s/token) |
| `relogio_s` (V4) | `gen_ai.server.request.duration` | idem |
| `prompt_tokens` | `gen_ai.client.inference.usage.input_tokens` | nosso V2 sai deste |
| `completion_tokens` | `…usage.output_tokens` | |
| `cached_tokens` | `…usage.cache_read.input_tokens` | **adicionado dia 30/11, e o padrão tem o mesmo conceito** |
| `tokens_raciocinio` | `…usage.reasoning.output_tokens` | ver abaixo — aqui divergimos, e estamos errados |
| `erro` | `error.type` | o padrão exige **baixa cardinalidade** |
| `trechos` / `similaridades` | `gen_ai.retrieval.documents[{id, score}]` | **a Fase R-2 inventou o mesmo campo** |
| `TOPK` | `gen_ai.retrieval.top_k` | idem |
| `rag_s` | `gen_ai.retrieval.duration` | idem |

Que a Fase R-2 tenha gravado `top_k`, `documents` e `score` por conta própria,
e que o padrão defina exatamente esses três, é um bom sinal sobre o desenho —
mas o útil é o contrário: **usar os nomes deles de graça.**

---

## O que vale trazer

### 1. Promover `tokens_raciocinio` de **guarda** a **indicador** — e temos a medição que obriga isso

O `n8n/README.md` diz hoje, literalmente:

> `tokens_raciocinio` é **guarda, não indicador**: tem de ser zero.

Isso era verdade quando todos os motores eram Qwen3 com `enable_thinking:
False`. **A Fase O derrubou:** no `gpt-oss-120b`, **74% dos tokens gerados**
são raciocínio — 281 de 336 num item — e o `/no_think` não o impede, porque é
convenção do Qwen. Não é anomalia a zerar: é **a maior parte do custo de
geração daquele motor**.

O padrão trata assim desde o começo: `reasoning.output_tokens` é um **contador
de uso**, subconjunto de `output_tokens` — a mesma relação que `cache_read`
tem com `input_tokens`. É a modelagem certa, e é a que a Fase O-b usou para
provar que `reasoning_effort: low` corta 57% da geração sem perder nota.

**Custo de adotar:** trocar um parágrafo de documentação e mover a coluna das
"guardas" para a tabela de velocidade. Nada de código.

### 2. A advertência sobre somar tokens em camadas — que é um risco real nosso

O padrão avisa, em caixa alta:

> *Não some `gen_ai.usage.*` sobre todos os spans sem filtrar por nome de
> operação. Os mesmos tokens podem ser reportados em vários tipos de span:
> spans de agente e de inferência, ou spans de inferência vindos de gateways e
> de camadas diferentes da infraestrutura.*

**É exatamente a nossa topologia.** O `llama-server` conta tokens no
`print_timing`, e o LangGraph conta os mesmos tokens no `usage`. Hoje não
somamos os dois — mas a Fase O me obrigou a ler os dois lados, e foi ali que
apareceu a divergência `754` contra `694` (a diferença eram 60 tokens de
template servidos do cache). Registrar **de qual camada veio cada número** é
barato agora e evita um erro silencioso depois.

### 3. Histograma em vez de média — o princípio, não a ferramenta

O padrão especifica todo tempo como **histograma com fronteiras de bucket
explícitas** (`0.01, 0.025, …, 30, 60`), nunca como média, e manda usar
percentis para detectar outliers.

Com **n = 5** por rota, histograma aqui seria teatro. Mas o princípio já nos
mordeu **duas vezes em um dia**:

- o `tps` médio do `1.7B` caiu de 5,66 para 4,52 por causa de **uma** resposta
  de 1 token, onde `tps` não tem significado;
- o TTFT do `4B` "saiu do SLA" por causa do **primeiro item**, que pagava a
  paginação do EBS — sem o primeiro, 3,91 → 3,85 s.

Nos dois casos a média escondeu e a inspeção item a item revelou.
**Adoção proporcional ao n que temos:** publicar `min / mediana / máx` ao lado
da média nas tabelas de relógio e TTFT. Com cinco pontos isso cabe, e teria
mostrado os dois casos sem eu precisar ir ao dado cru.

### 4. `error.type` com cardinalidade baixa

Nosso `erro` é texto livre. O padrão quer uma classe curta (`timeout`,
`500`, `_OTHER`). A **Fase N** — resiliência, matar um rank no meio da fila —
precisa **contar erros por classe**, e texto livre não agrega. Trocar antes da
Fase N é barato; depois, não.

### 5. Os nomes do padrão no esquema de resultado — mas como **mapa**, não como renomeação

Tentador: adotar `gen_ai.*` nos nossos JSON e o lab passa a cuspir dado
ingerível por qualquer stack de observabilidade.

**Não recomendo renomear.** Quebraria a comparabilidade de mais de 110
medições já publicadas, e a regra deste projeto é não mexer em instrumento que
já produziu número sem reavaliar tudo. O que custa quase nada e entrega o
mesmo valor didático é a **tabela de mapeamento acima**, publicada: o aluno vê
que os indicadores que ele mediu têm nome na indústria.

---

## O que **não** vale trazer

**As integrações da Elastic.** São todas para API hospedada de terceiro.
Nenhuma enxerga nosso `llama.cpp`.

**Rodar Elastic/Kibana no lab.** Seriam Elasticsearch mais Kibana num cluster
de sete `r5.large` com 2 vCPU cada, onde o Arranjo C já ocupa `node1`,
`node3`, `node5` e `node6`. Competiria por CPU com os motores e **contaminaria
exatamente a medição que o painel existe para mostrar**. O n8n já custa ~132
MiB e é o limite do que cabe.

**Dashboards de custo em dólar por token.** É o caso de uso que a Elastic mais
destaca, e é o que **menos** serve aqui. A unidade de custo deste projeto é
`nós × relógio`, escolhida de propósito para não depender de preço: todas as
instâncias são `r5.large`, então a razão entre motores é verdadeira em
qualquer região e qualquer contrato. Trocar isso por `$/1k tokens` trocaria um
número que o aluno pode conferir por um que ele teria de aceitar — e, num lab
do AWS Academy, por um número que nem existe.

**Métricas de agente** (`invoke_agent.duration`, `tool_calls`,
`inference_calls`). Não temos agentes. O LangGraph aqui é um grafo de dois
nós, não um agente com ferramentas.

---

## Resumo

| ideia | veredicto | custo |
| :--- | :--- | ---: |
| **CPU e memória do nó por item** | **adotar — o melhor achado** | `metrics-server` já roda |
| fatia de tráfego por motor (o roteador) | **adotar** | um campo |
| tokens empilhados: prompt contra completion | **adotar** | só gráfico |
| `reasoning.output_tokens` como indicador, não guarda | **adotar** — a Fase O obriga | um parágrafo |
| registrar de qual camada veio cada contagem de token | **adotar** | um campo |
| `min / mediana / máx` ao lado da média | **adotar** | `avaliar.py` |
| `error.type` de baixa cardinalidade | **adotar antes da Fase N** | pequeno |
| tabela de mapeamento nosso ↔ OpenTelemetry | **adotar** (didático) | este arquivo |
| renomear nosso esquema para `gen_ai.*` | **não** — quebra 110 medições | alto |
| integrações Elastic | **não se aplica** — só API hospedada | — |
| Elastic/Kibana no cluster | **não** — contamina a medição | alto |
| custo em dólar por token | **não** — enfraquece o argumento | — |
| métricas de agente | **não** — não temos agentes | — |

A conclusão que me parece a mais útil para a aula: **o lab já mede, por
caminho próprio, quase tudo o que o padrão da indústria define** — e os dois
lugares em que divergimos (raciocínio tratado como anomalia, média no lugar de
distribuição) são exatamente os dois que produziram erro de leitura nesta
semana. O padrão não traz indicador novo; **traz a razão pela qual os nossos
dois furos eram previsíveis.**

---

# Parte 2 — a matriz de performance por modelo

Segunda página avaliada, a pedido:
[LLM performance matrix](https://www.elastic.co/docs/solutions/observability/ai/llm-performance-matrix).
Esta sim tem conteúdo: **oito modelos open-source com nota por tarefa.**

## O que a matriz é, e o que ela não é

Oito casos de uso (perguntas sobre alertas, sobre APM, insights contextuais,
recuperação de documentação, operações de Elasticsearch, geração de ES|QL,
execução de conector, recuperação de conhecimento), pontuados de 0 a 100 e
convertidos em quatro faixas: **Excellent** (84–100), **Great** (75–83),
**Good** (45–74), **Poor** (0–44).

Três ressalvas que precisam vir antes de qualquer uso do dado:

1. **O juiz é um LLM.** Todas as notas foram geradas com o **Gemini 2.5 Pro**
   como avaliador, e a própria página manda usar o mesmo juiz para comparar.
   A nossa avaliação é por **gabarito** — determinística e conferível à mão.
   São dois métodos diferentes, e o nosso é mais verificável; o deles escala
   para tarefas abertas, onde não há gabarito.
2. **As tarefas são as da Elastic**, não as nossas. "Geração de ES|QL" não diz
   nada sobre triagem de e-mail.
3. **São resultados de teste interno**, sem `n` publicado nem intervalo.
   Quatro faixas escondem o quanto duas notas vizinhas realmente diferem — o
   mesmo problema que a nossa bateria tem com `n = 5`, e que nós declaramos.

## Os oito modelos open-source, contra o teto do lab

Nosso teto: sete `r5.large`, 2 vCPU e ~14 GiB úteis por nó; discos `/models`
de **10 GB** nos `node1`–`node4` e de **80 GB** no `node5` e `node6`.

| modelo | total | ativos | Q4/MXFP4 | cabe? |
| :--- | ---: | ---: | ---: | :--- |
| DeepSeek-V3.1 | 671B | 37B | ~400 GB | **não** — 5× o cluster inteiro |
| Llama-4-Maverick-17B-128E | ~400B | 17B | ~240 GB | **não** |
| Qwen2.5-72B-Instruct | 72B | 72B | ~43 GB | **não** — denso, 72B ativos dariam ~0,2 tok/s |
| Llama-3.3-70B-Instruct | 70B | 70B | ~42 GB | **não**, pela mesma razão |
| Gemma-3-27b-it | 27B | 27B | ~16 GB | tecnicamente sim, em 2 nós — a **0,52 tok/s** |
| Mistral-Small-3.2-24B | 24B | 24B | ~14 GB | idem, **~0,58 tok/s** |
| `gpt-oss-120b` | 120B | 5,1B | 59 GiB | **já medido** (Fase O): 6 nós |
| **`gpt-oss-20b`** | **21B** | **3,6B** | **11,28 GiB** | **sim, em UM nó** |

Os quatro primeiros estão fora por tamanho. O `Gemma-3-27b` e o
`Mistral-Small-24B` cabem fisicamente e são **inúteis na prática**: densos,
com 24 a 27B ativos, a régua prevê meio token por segundo — pior que o
`Qwen3-14B`, que já está no limite do aceitável.

## O achado: `gpt-oss-20b`

Confirmado na API do HuggingFace: `gpt-oss-20b-MXFP4.gguf` tem
**12.109.566.624 bytes = 11,28 GiB**. Cabe no `node5` ou no `node6` (os de
disco grande), num nó só.

E é o melhor teste que sobrou no projeto, por três razões independentes:

**1. É a demonstração mais limpa possível da régua de parâmetros ativos.**
O arquivo é **1,35× maior** que o do `Qwen3-14B` (11,28 contra 8,38 GiB) e
tem **um quarto** dos parâmetros ativos (3,6B contra 14B). A régua diz que
ele roda **~4× mais rápido** apesar de ser o arquivo maior. Nada que já
medimos mostra isso de forma tão direta.

> **Previsão registrada, antes de medir:** `k` entre 11,6 (âncora do `4B`) e
> 14,0 (âncora do `14B`), então **3,2 a 3,9 tok/s** — contra 1,00 tok/s
> medido no `Qwen3-14B` e 1,94 no `gpt-oss-120b`.

**2. É irmão de um modelo que já medimos.** Temos o `gpt-oss-120b` com nota
0,97 (e 1,00 com `reasoning_effort: low`) na rota assíncrona. Comparar 20b
contra 120b na **mesma família** isola escala de tudo o mais — e a alavanca
do `reasoning_effort`, descoberta na Fase O-b, vale igual nele.

**3. A Elastic publicou um veredicto que dá para contradizer.** Na matriz, o
`gpt-oss-20b` é **Poor em 4 das 8 tarefas**, enquanto o `gpt-oss-120b` é
Excellent ou Great em quase todas. Se na **nossa** bateria de triagem o 20b
chegar perto do 120b, está medida a lição mais difícil de ensinar sobre
benchmark:

> **Nota de benchmark não transfere entre tarefas.** O mesmo modelo é "Poor"
> para gerar ES|QL e pode ser ótimo para classificar o sentimento de um
> comentário. Quem escolhe modelo por tabela de terceiro está escolhendo pela
> tarefa de outra pessoa.

E se ele ficar muito abaixo do 120b, a conclusão é a outra, igualmente útil:
a matriz acertou, e **5,1B de ativos contra 3,6B** custa 6 nós contra 1 por
uma razão real.

**Custo da fase:** ~11,28 GiB de download (~80 s a 140 MB/s), carga de uns 40
s, e a bateria de 10 perguntas — pela previsão de tok/s, algo entre 12 e 18
min. **Um nó.** É mais barato que a Fase Q.

## O que mais vale trazer da matriz

**A estrutura, não as notas.** Oito colunas de tarefa em vez de um número
único é exatamente o argumento que o balanço já levantava: a nossa manchete é
uma nota média, e ela é defensável para diferença grande e enganosa para
diferença pequena. **Publicar a nossa tabela por tarefa** — acertou o
`pag-02`? inventou o `sin-05`? — em vez de só a média, é a mesma ideia, e a
matriz é um bom argumento de autoridade para adotá-la.

**As faixas nomeadas** (Excellent / Great / Good / Poor) tornam a leitura
imediata em aula. Mas elas **escondem o intervalo**, e com `n = 5` o nosso
intervalo é largo. Se adotarmos faixa, ela tem de vir junto com o aviso de que
uma resposta vale 20 pontos — senão troca-se precisão por conveniência.

**O contraste de método é aula pronta.** Eles usam **LLM como juiz**; nós
usamos **gabarito**. Vale a pena mostrar os dois lado a lado: o gabarito é
verificável e não escala para tarefa aberta; o juiz escala e introduz o viés
do próprio juiz — e a página admite isso ao exigir o mesmo juiz para
comparar. Dá uma discussão de 10 minutos com material dos dois lados.

## Resumo da parte 2

| ideia | veredicto |
| :--- | :--- |
| **rodar o `gpt-oss-20b`** | **sim** — melhor teste restante: 1 nó, ~15 min, três perguntas de uma vez |
| publicar nossa tabela **por tarefa**, não só a média | **sim** — a matriz é o argumento |
| faixas nomeadas para a nota | **talvez** — só com o aviso do `n` junto |
| contraste juiz-LLM × gabarito como tema de aula | **sim** — material dos dois lados |
| usar as notas da matriz como previsão para a nossa bateria | **não** — tarefa e juiz diferentes |
| Gemma-3-27b / Mistral-Small-24B | **não** — cabem no disco e não no relógio (~0,5 tok/s) |
| os quatro modelos de 70B para cima | **não** — nem no cluster inteiro |

---

# Parte 3 — o avaliador deles, contra o nosso

Terceira referência avaliada, a pedido: o
[framework de avaliação do Observability AI Assistant](https://github.com/elastic/kibana/blob/main/x-pack/solutions/observability/plugins/observability_ai_assistant_app/scripts/evaluation/README.md).
O README é só setup e flags; o que interessa está nos cenários. As sete
pastas (`alerts`, `apm`, `connector`, `documentation`, `elasticsearch`,
`esql`, `kb`) são as mesmas colunas da matriz.

## Como um critério é escrito lá

```ts
const conversation = await chatClient.complete({
  messages: 'Are there any active alerts over the last 4 hours?',
});

const result = await chatClient.evaluate(conversation, [
  'Correctly uses the `alerts` function to fetch data for the current time range',
  'Retrieves 2 alerts',
  'Responds with a summary of the current active alerts',
]);
```

Três coisas, e as três são decisões de desenho:

1. **O critério é uma frase em português corrente** (bem, inglês), não um
   regex. Quem lê o teste entende o que está sendo cobrado.
2. **São vários critérios por pergunta**, cada um verificável sozinho.
3. **Quem julga é outro LLM.**

E o cenário **constrói o mundo antes de perguntar**: cria a regra de APM,
indexa dados sintéticos, dispara a regra, espera o índice atualizar. A
pergunta é feita contra um estado conhecido e recém-montado.

## O confronto

| | Elastic | nosso `avaliar.py` |
| :--- | :--- | :--- |
| critério | frase em linguagem natural | mecanismo determinístico (`resposta_exata`, `rotulos_esperados`, `deve_conter`, `fidelidade`) |
| juiz | **outro LLM** (Gemini 2.5 Pro) | **código** |
| reprodutível | não — o juiz é estocástico | **sim, bit a bit** |
| tarefa aberta | **escala** | não escala |
| erro do próprio avaliador | difícil de ver | **visível** — achamos cinco defeitos de comparador esta semana, todos lendo resposta crua |
| mundo da pergunta | **construído na hora** | anexos fixos em arquivo |
| infra exigida | Elasticsearch + Kibana + conector `.gen-ai` | `python3` |

Nenhum dos dois domina. O nosso é conferível à mão e pega o próprio erro — o
`12.` reprovado contra o `12` aprovado só apareceu porque o veredicto é
mecânico e dá para auditar. O deles mede o que gabarito não alcança.

## O que vale trazer

### 1. Vários critérios por pergunta, em linguagem natural, **ao lado** do mecanismo

Esta é a melhor ideia das três páginas, e conserta o nosso problema
metodológico mais citado: **com 5 perguntas por rota, uma resposta vale 20
pontos.** O `pag-02` já faz isso sem ter sido planejado assim — seis rótulos
viram "errou 2/6", crédito parcial de graça. As perguntas `sin-*` não: são
pass/fail num `resposta_exata` só.

Escrever **2 ou 3 critérios por pergunta** dá crédito parcial em todas, e
baixa o peso de uma resposta de 20 pontos para 6 ou 7. **Não exige juiz
nenhum** — os critérios continuam sendo checados por mecanismo; o que muda é
a granularidade.

E a frase em linguagem natural entra no `perguntas.json` ao lado do
mecanismo, para o aluno ler **o que está sendo cobrado** sem abrir o Python.
Hoje o gabarito é uma lista de regex e marcas, ilegível para quem está
aprendendo.

### 2. Uma fase nova: **o juiz LLM concorda com o gabarito?**

Esta é a ideia que vale uma fase inteira, e nasce do confronto acima.

Temos algo que a Elastic não tem: **gabarito determinístico como verdade de
referência**, e ~110 respostas cruas já gravadas. Então dá para medir o que
quase ninguém mede:

> Rodar os nossos próprios motores como **juiz** sobre as respostas já
> guardadas, e comparar o veredicto deles com o do gabarito.

O que sai disso, tudo em número:

- **concordância por motor-juiz**: o `Qwen3-4B` julgando concorda com o
  gabarito em quantos dos casos? E o `30B-A3B`?
- **viés de generosidade**: o juiz aprova mais ou menos que o gabarito?
  (a suspeita, que fica registrada como previsão: **aprova mais**);
- **autoavaliação**: o motor julgando a **própria** resposta concorda mais
  consigo mesmo que com o gabarito? É o viés mais citado e o menos medido.

**Custo: zero de infraestrutura nova.** As respostas estão no repositório, os
motores já sobem pelo `fechar.sh`, e julgar uma resposta é um prompt curto.
Dez minutos de bateria.

E o retorno didático é alto: o aluno vê, com dado dele, **por que a indústria
usa juiz LLM** (escala para o que gabarito não alcança) **e o que isso
custa** (concordância medida, não assumida). Hoje a aula só pode afirmar que
o método tem limite; depois dessa fase, pode mostrar qual.

### 3. Construir o mundo antes de perguntar — **não** vale aqui

O cenário deles indexa dados sintéticos e dispara uma regra para que a
pergunta tenha resposta verificável. É elegante e é o caminho certo quando o
sistema sob teste consulta estado vivo.

O nosso não consulta: os anexos são arquivos fixos, de propósito, porque é
isso que torna as sete baterias comparáveis entre si e entre alunos. Trocar
por estado gerado na hora **quebraria a comparabilidade** sem comprar nada —
o modelo lê o mesmo texto de qualquer jeito.

## Resumo da parte 3

| ideia | veredicto |
| :--- | :--- |
| 2–3 critérios por pergunta, com a frase em linguagem natural ao lado do mecanismo | **adotar** — conserta "uma resposta vale 20 pontos" sem precisar de juiz |
| **Fase nova: concordância juiz-LLM × gabarito** | **adotar** — zero infra nova, ~10 min, e mede o que quase ninguém mede |
| trocar nosso gabarito por juiz LLM | **não** — perderíamos reprodutibilidade e a capacidade de achar erro do próprio avaliador |
| rodar o framework deles | **não** — exige Elasticsearch, Kibana e conector `.gen-ai` |
| construir o mundo antes de perguntar | **não** — quebra a comparabilidade e não compra nada com anexo fixo |
