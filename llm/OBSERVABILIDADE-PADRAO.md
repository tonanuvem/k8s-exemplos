# O que a observabilidade de LLM "de mercado" tem, e o que vale trazer

Avaliação feita em 02/12/2026 a pedido, a partir da página de
[LLM observability da Elastic](https://www.elastic.co/docs/solutions/observability/applications/llm-observability).

## Primeiro, o achado sobre a página em si

**Aquela página não traz dashboards nem lista de indicadores.** Ela afirma que
existem dashboards "out-of-the-box" e descreve casos de uso; o que aparece de
concreto é a tabela de quais provedores têm métricas e quais têm logs
(Bedrock, Anthropic, Azure OpenAI, Vertex AI, Microsoft Foundry, OpenAI).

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
