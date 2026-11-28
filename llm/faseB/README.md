# Fase B — `distributed-llama` (tensor parallelism) em 4 nós

O mesmo `Qwen3-30B-A3B` da Fase A, agora repartido por **tensor parallelism**
em vez de pipeline. Subir com `sh aplicar.sh` no master.

```
node5          dllama-api   (root: lê o .m, distribui os pesos, E computa)
node1..node3   dllama worker
node4          ocioso nesta fase
```

Esta fase existe para decidir a **hipótese central do plano**: tensor
parallelism supera pipeline parallelism em CPU?

## A resposta: sim na geração, e não no prefill

Medido com `../medir.sh` — mesmo prompt (28 tokens), mesmo caminho de rede
(n8n → LangGraph → `motor:8080`), servidor quente nos dois casos, 3 execuções:

| | Fase A — PP (`llama.cpp` RPC) | Fase B — TP (`distributed-llama`) | |
| :--- | ---: | ---: | :--- |
| Geração | 4,00 tok/s | **5,42 tok/s** | **TP +35%** |
| TTFT (28 tokens) | **0,30 s** | 3,69 s | **PP 12× mais rápido** |
| por token de prefill | ~11 ms | ~132 ms | |
| Nós computando | 4 (+1 de relay) | 4 (um deles é o root) | |

Execuções individuais:

```
Fase A:  tps=4.01 / 4.01 / 3.99     ttft=5.02 (fria) / 0.32 / 0.29
Fase B:  tps=5.45 / 5.43 / 5.37     ttft=3.63 / 3.62 / 3.83
```

> A primeira execução da Fase A deu **TTFT de 5,02 s** e as seguintes 0,3 s. É
> aquecimento (page-in do mmap, alocação do KV). Isso corrige um número do
> README da Fase A: os "212 ms/token de prefill" foram medidos frios. Quente e
> com 28 tokens, o prefill do `llama.cpp` é **~11 ms/token**.

## Por que TP ganha na geração: olhe a CPU, não o relógio

| | CPU por nó durante a inferência |
| :--- | ---: |
| Fase A — ranks | 357m, 387m, 403m, 487m |
| Fase B — workers | 1662m, 1664m, 1754m |

É o mecanismo inteiro num par de colunas. Em **pipeline**, o token atravessa os
ranks em sequência: enquanto o rank 2 trabalha, os outros três esperam. Quatro
máquinas entregam, somadas, pouco mais que uma. Em **tensor parallelism**, os
quatro nós computam a *mesma* camada ao mesmo tempo, cada um com sua fatia —
daí ~1,7 núcleo ocupado em cada um, contra ~0,4.

(São médias amostradas pelo metrics-server, não perfilamento; servem para o
sentido do efeito, que é grande, e não para a terceira casa decimal.)

PP, em troca, mal usa a rede. TP sincroniza a cada camada, e é por isso que o
ganho fica em 35% e não em 4×: a rede do cluster come o resto.

## Por que TP perde no prefill, e por que isso importa mais do que parece

3,69 s para 28 tokens são ~132 ms por token de prompt — quase o custo de um
token *gerado* (184 ms). Ou seja: **processar o prompt sai quase tão caro
quanto escrever a resposta.** No `llama.cpp` o prefill é ~11 ms/token, **23×**
mais barato que o próprio decode dele (250 ms/token).

Não é por falta de batch: o `dllama` faz prefill em lote e o default é
`--nbatches 32` (`src/app.cpp`), e os 28 tokens cabem num lote só. O lote está
lá e rende pouco — fica como pergunta aberta se é o GEMM, se é o roteamento de
especialistas do MoE (cada token do lote ativa experts diferentes, então o
lote amortiza menos peso que num modelo denso), ou se é o sincronismo por
camada. `--nbatches` é o botão a mexer antes de concluir.

**A consequência é de projeto, não de curiosidade.** Extrapolando para um
prompt de RAG de 2.000 tokens:

| | prefill estimado de 2.000 tokens |
| :--- | ---: |
| PP (`llama.cpp`) | ~22 s |
| TP (`distributed-llama`) | ~4,5 min |

Então a matriz de decisão do plano não tem um vencedor único:

- **resposta longa, prompt curto** (chat, geração) → **TP**, 35% mais rápido;
- **prompt longo** (RAG, documento, histórico grande) → **PP**, e com folga.

Falta medir isso de fato com prompt longo — a extrapolação acima é linear e
pode estar otimista para os dois lados.

## O modelo está de fato repartido

| pod | nó | RAM |
| :--- | :--- | ---: |
| `motor-fase-b` (root) | node5 | 7.195 MiB |
| `dworker1` | node1 | 4.340 MiB |
| `dworker2` | node2 | 4.340 MiB |
| `dworker3` | node3 | 4.340 MiB |
| | **total** | **~19,7 GiB** |

O root fica com mais que os workers — além da própria fatia ele faz mmap do
`.m` para distribuir os pesos, e o excedente é page cache. O essencial é o de
sempre: **nenhum `r5.large` isolado caberia**, com 14,3 GiB úteis.

## O que a comparação tem de assimétrico

Vale dizer, porque não dá para esconder e não muda a conclusão:

1. **A Fase A usa 5 máquinas, a Fase B usa 4.** Em PP o coordenador fica fora
   dos ranks (só faz relay, `-ngl 99`); em TP o root é um dos 2^n nós e
   computa. TP ganhou com **menos** hardware, o que reforça o resultado em vez
   de enfraquecê-lo.
2. **O `node4` fica ocioso na Fase B.** O `distributed-llama` só roda em 1, 2,
   4... 2^n nós, e o root precisa do arquivo do modelo em disco — que só existe
   no `node5`, o nó com o volume de 80 GB. Root no node5 ⇒ sobram 3 vagas de
   worker. É uma restrição operacional real da engine: **o layout de disco
   amarra a topologia**, coisa que o `llama.cpp` RPC não tem, porque lá o dono
   do arquivo está fora dos ranks.
3. **O root divide o node5 com n8n e LangGraph.** Medido durante a inferência:
   n8n 4m de CPU, LangGraph 5m. Ruído.
4. **Q40 contra Q4_K_M.** O `dllama` não lê GGUF e só aceita `q40` com buffer
   `q80`. Mesma família de 4 bits, 17,0 contra 17,3 GiB — 300 MiB em 17 GiB.
   Não é o mesmo esquema de quantização, e isso é o limite de precisão desta
   comparação.

## Descobertas de método

### O `distributed-llama` não publica binário

A release v0.17.1 traz só fonte, e não existe imagem oficial. Pior: o
`Makefile` usa `-march=native`, então binário compilado numa máquina pode
morrer de SIGILL em outra. A saída foi um `initContainer` que **compila no
próprio nó** e cacheia em `/models/dllama/v0.17.1/`. Leva ~90 s por nó, uma
vez só. Detalhes em [`00-binarios.md`](00-binarios.md).

### A readiness probe óbvia está errada

O worker chama `serve()` uma vez, aceita a conexão do root e **fecha o socket
de escuta enquanto a sessão dura** (`runWorkerApp`, `src/app.cpp`). Com uma
`readinessProbe` de TCP na 9999, os três workers ficavam `0/1 Running` com a
inferência funcionando — e, pior, o kubelet os tira dos endpoints do Service,
de modo que um restart do root não encontraria mais worker nenhum. Os
Deployments dos workers ficaram **sem readiness probe**, de propósito. Quem
valida a topologia é o root ficar `Ready`: ele só responde depois de
distribuir os pesos.

### O interruptor de raciocínio não é portável — e aqui nem foi preciso

A Fase A desligava o raciocínio do Qwen3 com
`extra_body={"chat_template_kwargs": {"enable_thinking": False}}`. O
`dllama-api` **ignora** esse campo (não rejeita, ignora): ele monta o template
em C++ e só expõe `--chat-template chatml | chatml_thinking | llama3 | ...`.
O `/no_think` no prompt funciona nas duas engines, e por isso é ele que está
no prompt padrão do [`../medir.sh`](../medir.sh).

Surpresa: **nesta engine o Qwen3 não gerou bloco de raciocínio nem sem o
`/no_think`** — 63 tokens visíveis, nenhum `<think>`. A armadilha de TTFT de
fator 100 da Fase A simplesmente não reproduz aqui. O que confirma a regra em
vez de dispensá-la: a medição depende do template que a engine monta, então
todo número de TTFT tem de dizer com qual template foi tirado.

### O `dllama-api` não loga nada no stdout do container

`kubectl logs` do root vem vazio. O código escreve com `printf` e só dá
`fflush` ao fim de cada requisição, e sem tty o stdout fica em buffer. Para
diagnosticar a subida, olhe o log dos **workers** — eles imprimem cada tensor
recebido (`💿 Loaded ...`).

### Nome de Service funciona para os workers

A conexão do root resolve por `getaddrinfo()` (`nn-network.cpp`), então
`--workers dworker1:9999 ...` aceita nome de Service. Já o `--host` do bind usa
`inet_addr()` e exige IP literal — daí `0.0.0.0`. E `--workers` consome todos
os argumentos seguintes que não comecem com `-`, então **tem de ser o último**.

## Trocar de fase

As duas não convivem: os pods das duas segurariam ~4,3 GB cada nos mesmos nós,
e o Service `motor` balancearia entre engines diferentes. O `aplicar.sh` desliga
a Fase A ao subir. Para voltar:

```bash
kubectl -n llm scale deploy/motor-fase-b --replicas=0
for i in 1 2 3; do kubectl -n llm scale deploy/dworker$i --replicas=0; done
for i in 1 2 3 4; do kubectl -n llm scale deploy/rank$i --replicas=1; done
kubectl -n llm scale deploy/motor-fase-a --replicas=1
```

n8n e LangGraph não mudam em nenhuma direção: o root herda `app: motor` e
responde no mesmo `motor:8080`. É a terceira engine servida pelo mesmo Service
sem a camada de cima saber.

## Pendências

- **Prompt longo (RAG)**, agora com prioridade: é onde as duas engines se
  invertem, e a estimativa de 22 s contra 4,5 min é extrapolação linear.
- **`--nbatches`**, o botão mais promissor da Fase B, intocado.
- **Baseline de 1 nó** para dimensionar o ganho absoluto das duas.
- **`node4` ocioso**: medir TP em 2 nós daria o escalonamento (2 → 4) e diria
  se vale quebrar o layout de disco para usar os 4 nós "certos".
