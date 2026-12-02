# Balanço: o que está medido, e o que falta para a aula

Escrito em 30/11/2026, depois de fechar as Fases I, I-b, T-3, O, O-b, Q e R-2.
Serve a uma pergunta só: **o que já pode ser ensinado com número, e o que
precisa mudar no n8n para que o aluno veja isso acontecer em vez de ler log.**

Os números abaixo saíram dos CSVs guardados em cada `medicoes/`, não de
memória. Onde o PLANO trazia valor *derivado*, o derivado foi substituído pelo
**medido** — e em dois casos eles divergem muito.

---

## 1. A tabela mestra: 7 baterias, 5 motores, tudo medido em 30/11

| fase | motor | nós | rota | TTFT | relógio/item | itens/hora | **nota** |
| :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| I | `Qwen3-1.7B` | 1 | síncrona | **1,50 s** | 5,0 s | — | 0,52 |
| I | `Qwen3-1.7B` | 1 | assíncrona | — | 23,0 s | **156,5** | 0,71 |
| I-b | `Qwen3-4B` | 1 | síncrona | 3,88 s | 12,2 s | — | **0,89** |
| I-b | `Qwen3-4B` | 1 | assíncrona | — | 49,4 s | 72,9 | 0,82 |
| I | `Qwen3-30B-A3B` TP | 4 | síncrona | 5,29 s | 11,2 s | — | 0,84 |
| I | `Qwen3-30B-A3B` TP | 4 | assíncrona | — | 115,8 s | 31,1 | 0,84 |
| Q | `Qwen3-14B` | 1 | síncrona | 13,45 s | 29,2 s | — | 0,84 |
| Q | `Qwen3-14B` | 1 | assíncrona | — | 149,2 s | 24,1 | 0,82 |
| O | `gpt-oss-120b` PP | 6 | assíncrona | — | 218,2 s | 16,5 | 0,97 |
| O-b | `gpt-oss-120b` `low` | 6 | assíncrona | — | 155,8 s | 23,1 | **1,00** |
| R-2 | `1.7B` **+ RAG** | 1+1 | síncrona | 5,21 s | 9,7 s | — | **1,00** |

> **Duas divergências grandes contra o PLANO, e as duas a favor do lab.** O
> PLANO derivava 57,9 itens/hora para o `1,7B` na rota assíncrona; **medido:
> 156,5**. E derivava 10,6 para o `gpt-oss-120b`; medido 16,5 (23,1 com
> `low`). A derivação era pessimista porque somava prefill e geração sem contar
> reuso de prefixo.

### O que cada fase respondeu

| fase | pergunta | resposta medida |
| :--- | :--- | :--- |
| **I / I-b** | qual motor em cada rota? | síncrona é do **`4B`** (0,89, TTFT 3,88 s dentro do SLA de 5 s); assíncrona é do **`30B-A3B`** por vazão × qualidade |
| **T-3** | fine-tuning substitui RAG? | **não.** Few-shot move **forma** e não move fato: Q1 inalterado em **10 de 10** perguntas, nos dois motores |
| **O** | para que serve o modelo de 59 GiB? | melhor qualidade (0,97) e **pior decisão**: 16,5 itens/hora em 6 nós, e **inventou** a política de devolução |
| **O-b** | o raciocínio todo é necessário? | **não.** `reasoning_effort: low` cortou **57%** dos tokens gerados e a nota **subiu** para 1,00 |
| **Q** | a régua de parâmetros ativos vale acima de 5,1B? | **vale**: previ 1,0–1,1 tok/s, medido 1,00–1,02 (`k`=14,0 contra 13,8, erro de 1,4%) |
| **Q** | modelo denso maior é melhor? | **não.** O `14B` empata com o `4B` (0,82) gastando **3× o relógio**; e o `30B-A3B`, com **3B ativos**, bate os dois |
| **R-2** | o que conserta alucinação factual? | **RAG, e só.** O `1,7B` com busca acertou onde o `120b` sem busca inventou — e **a busca custa 1 ms** |

### As três frases que o projeto hoje defende com medida

1. **Tamanho não compra honestidade factual.** O maior modelo que cabe no lab
   alucinou com *mais* confiança que o menor: o `1,7B` disse "14 dias" e parou;
   o `120b` disse "30 dias corridos, desde que em perfeitas condições e com a
   embalagem original" — e o documento diz que a embalagem **não** é exigida.
2. **Fine-tuning e RAG não competem.** Um ensina *como* responder, o outro
   fornece *o que* responder.
3. **"RAG é mais lento" está errado do jeito que importa.** A busca custa 1 ms;
   o custo é o **contexto recuperado entrando no prefill** (2,8 a 4,6% do item
   vai na busca, o resto é prompt maior).

---

## 2. O estado real do n8n, que é o ponto de partida da sua próxima etapa

Aqui vai o fato desconfortável, e é ele que decide o desenho da aula:

> **O n8n implementa as duas rotas, mas não conduziu nenhuma medição.**

As sete baterias da tabela acima rodaram por `bateria.sh`, `fase-o.sh`,
`fechar.sh` e `rodar-rag.sh`, por **ssh no master**. O que existe no n8n hoje:

| fluxo | existe? | o que faz | mede? |
| :--- | :--- | :--- | :--- |
| `chat-sincrono` | **sim, rodou** | webhook → `langgraph-rapido` → responde | **não grava** — o nó `Gravar` está na especificação e **não está no export** |
| `triagem-assincrona` | **sim, rodou** | webhook → grava na fila → `202` com posição | não é medição, é enfileiramento |
| `triagem-consumidor` | **sim, rodou** | a cada minuto, pega a mais antiga → `langgraph-esperto` → grava | grava resultado, mas **só do `esperto`** |
| `bateria-fase-I` | **não** | está especificado nó por nó no `n8n/README.md` | nunca foi construído |

E há um segundo bloqueio, mais sério:

> **Os fluxos do n8n só conhecem dois motores.** Eles apontam para
> `langgraph-rapido` e `langgraph-esperto`, por URL fixa. Os três motores
> medidos depois — `langgraph-4b`, `langgraph-14b`, `langgraph-teto` — e o
> `langgraph-rag` **não existem para o n8n**. Cada um ganhou um LangGraph
> próprio justamente porque o `MOTOR_BASE_URL` é lido do ambiente no start.

O `n8n/README.md` registra que *"mudar o LangGraph para aceitar destino no
corpo do pedido"* foi **recusado**, para não quebrar a comparabilidade das 103
medições anteriores. **Essa razão caiu.** O instrumento já mudou hoje — a
captura de raciocínio obrigou a trocar o cliente HTTP do LangGraph — e eu
**reavaliei as seis baterias** depois: mexeu em um número. Comparabilidade
deixou de ser argumento contra.

### O que os consertos de hoje liberaram para o painel

Três campos que **não existiam** quando os fluxos foram desenhados:

| campo | antes | agora | o que mostra na aula |
| :--- | :--- | :--- | :--- |
| `prompt_tokens` | sempre nulo | **medido** | destrava o **V2** (prefill ms/token), vazio em todas as fases anteriores |
| `tokens_raciocinio` | sempre 0 (mentira) | **medido** | no `gpt-oss`, **74%** dos tokens gerados são raciocínio invisível |
| `cached_tokens` | não existia | **medido** | o **reuso de prefixo**, que derruba o prefill de 233 s para 12 s |

---

## 3. O que está didaticamente fraco hoje

**a) O aluno não vê a medição acontecer.** Ele vê um terminal com `ttft=...`.
O canvas do n8n existe para isso e está fora do caminho.

**b) O contraste mais forte do projeto não tem fluxo.** A Fase R-2 — a mesma
pergunta respondida errada sem busca e certa com busca — é o momento de aula
mais convincente que existe aqui, e roda por script.

**c) A bateria de 10 perguntas não ordena modelos próximos, e isso é certo mas
precisa ser dito.** Com 5 perguntas por rota, **uma resposta vale 20 pontos**.
Ela separa 0,52 de 0,89; não separa 0,82 de 0,84. Se o aluno não souber disso,
vai concluir que o `30B` "ganhou" do `14B` por 0,02.

**d) Nem toda fase cabe no tempo de um aluno.** Com **um ambiente por aluno**,
a concorrência é 1 e o relógio é todo dele — mas o `gpt-oss-120b` custa
**7 min 49 s de download + 16 min 56 s de carga + 21 min de bateria** e ocupa
os seis nós. Isso não é exercício, é demonstração.

### Classificação por viabilidade em aula

| fase | custo para **um** aluno | contraste | veredicto |
| :--- | ---: | :--- | :--- |
| **R-2 (RAG)** | ~4 min (609 MiB + 3 perguntas) | **inventou → acertou** | **o melhor exercício do conjunto** |
| **T-3 (few-shot)** | ~8 min, muda só o **prompt** | forma muda, fato não | **ótimo**: o único em que ele não mexe em infra |
| **I / I-b (1.7B vs 4B)** | ~15 min | 0,52 → 0,89 | **ótimo**: diferença grande e barata |
| **Q (14B)** | ~17 min (8,38 GiB) | "maior não é melhor" | **bom**, se houver tempo |
| **O / O-b (120b)** | ~46 min, 6 nós, exclusivo | 0,97 e perde a decisão | **demonstração do professor**, não exercício |

---

## 4. Material para a próxima etapa

> **Virou plano.** O que esta secao levanta foi ordenado por dependencia e
> custo em [`PLANO-2.md`](PLANO-2.md), junto com as fases J a N que nunca
> rodaram e com o que saiu da avaliacao do padrao de observabilidade.

Não é recomendação fechada — é o que eu levaria em conta ao desenhar.

### O desbloqueio que paga por si

**Fazer o `/run` do LangGraph aceitar o motor no corpo do pedido.** Com isso um
único fluxo do n8n atende os seis motores, o aluno escolhe o motor num campo em
vez de editar YAML, e os cinco LangGraph viram um. A razão que barrava isso
caiu, e sem esse passo qualquer fluxo novo nasce amarrado a dois motores.

### Os fluxos que faltam, em ordem de retorno didático

1. **`comparar` — o fluxo da Fase R-2.** Mesma pergunta, dois caminhos lado a
   lado: direto ao motor e via RAG. As duas respostas no canvas, uma do lado da
   outra. É o contraste mais forte do projeto e hoje não tem fluxo.
2. **`bateria` — o que está especificado e nunca foi construído.** Com `Loop
   Over Items` em lote 1, pulo de pergunta já respondida e o resumo no canvas.
   Substitui o `bateria.sh` e dá ao aluno a barra de progresso que o terminal
   não dá.
3. **`painel` — a leitura dos resultados.** Hoje quem calcula indicador é o
   `avaliar.py`. Um fluxo que leia os JSON e monte a tabela fecharia o ciclo
   sem ssh nenhum.

### Três coisas a decidir, que mudam o desenho

- **O aluno roda a bateria ou lê uma já rodada?** Rodar ensina mais e custa
  15–17 min por fase. Ler compara mais fases no mesmo tempo.
- **A nota entra na aula?** Ela é defensável para diferença grande e enganosa
  para diferença pequena. Talvez o indicador de aula deva ser **"acertou o
  `pag-02`?"** em vez de uma média.
- **O `120b` entra como quê?** Medição guardada, vídeo, ou os 46 min ao vivo
  como a demonstração que justifica tudo o mais.

### Contra o padrão da indústria

Avaliado em 02/12 a pedido, a partir da página de LLM observability da
Elastic: [`OBSERVABILIDADE-PADRAO.md`](OBSERVABILIDADE-PADRAO.md). Em
resumo — as integrações da Elastic são todas para **API hospedada de
terceiro** e não enxergam nosso `llama.cpp`; o que vale é o padrão que ela
implementa, as *GenAI semantic conventions* do OpenTelemetry. **Os
indicadores centrais deste projeto já coincidem com os de lá**, inclusive
o `top_k` e o `documents[{id, score}]` que a Fase R-2 inventou sozinha. Os
dois pontos em que divergimos são justamente os dois que produziram erro
de leitura esta semana: tratar raciocínio como anomalia a zerar, e
publicar média onde o padrão manda distribuição.

### O que ainda não foi medido

- a corrida de controle com **`EMBARALHAR=1`** (o experimento que isola o
  ganho do reuso de prefixo — hoje ele está medido por dentro, via
  `cached_tokens`, mas não controlado);
- **piso de similaridade** no RAG: o `rag-03` acertou **com contexto
  irrelevante** a 0,56 de similaridade, e nenhum limiar o barrou. Um RAG de
  produção precisa disso, e dá um exercício inteiro;
- **`TOPK=1` contra `TOPK=2`**: a busca errou o primeiro lugar no `rag-02` por
  margem de 0,013, e só acertou porque o segundo veio. Isso é uma aula sobre
  precisão de recuperação esperando para ser rodada em 4 minutos.
