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

## ⚠️ Retratação: a primeira medição de prefill estava errada

A primeira versão deste documento afirmava **"PP 12× mais rápido no prefill"**,
com `~11 ms/token` para o `llama.cpp` contra `~132 ms/token` para o
`distributed-llama`. **Está errado.** Os 11 ms/token não eram prefill: eram
**reaproveitamento de KV cache**.

A causa é um erro de método que vale mais que o número. As três execuções
mandavam o **mesmo prompt**. O `llama-server` guarda o prompt anterior no slot
e não refaz o prefill do prefixo comum — então as execuções 2 e 3 não
processaram prompt nenhum. A execução 1, que de fato fez prefill, deu TTFT de
5,02 s, e eu a descartei como "aquecimento".

Pior: as duas engines têm **políticas de cache diferentes**. O `dllama-api` tem
cache próprio (`NaiveCache`), mas ele só acerta quando a conversa **cresce** —
em `dllama-api.cpp`, a condição é `messages.size() > cacheSize`. Prompt único
repetido não acerta nada. Ou seja, o número do `llama.cpp` vinha com cache e o
do `dllama` sem. **A comparação comparava cache, não engine.**

O [`../medir.sh`](../medir.sh) agora põe um **nonce aleatório na primeira
posição** de cada prompt, o que invalida qualquer cache de prefixo (no fim não
resolveria: cache de prefixo só reaproveita prefixo comum), e lê
`usage.prompt_tokens` do próprio motor em vez de estimar por palavras.

Re-medido assim, com 47 tokens de prompt:

```
Fase A (PP), prompt curto:  ttft=7.20 / 7.75 / 7.90 s  ->  ~162 ms/token
                            tps=4.03 / 3.99 / 4.00
```

Os 162 ms/token confirmam, por outro caminho, os **212 ms/token** que a Fase A
havia registrado e que eu havia "corrigido" por engano. O número original
estava certo; a correção é que estava errada.

> **Regra:** toda medição de prefill tem de dizer o que fez contra o cache.
> Sem isso, você mede a política de cache da engine — que é uma coisa real e
> útil, mas não é prefill, e é diferente em cada engine.

## A geração: TP ganha, e esse número se sustentou

| | Fase A — PP (`llama.cpp` RPC) | Fase B — TP (`distributed-llama`) | |
| :--- | ---: | ---: | :--- |
| Geração, prompt curto | 4,00 tok/s | **5,42 tok/s** | **TP +35%** |
| Nós computando | 4 (+1 de relay) | 4 (um deles é o root) | |

Execuções individuais:

```
Fase A:  tps=4.01 / 4.01 / 3.99   (e 4.03 / 3.99 / 4.00 na re-medição com nonce)
Fase B:  tps=5.45 / 5.43 / 5.37
```

A geração não depende de cache de prompt, então esse lado da comparação
atravessou a correção intacto — e a re-medição com nonce o reproduziu.

## Prompt longo: a Fase A está medida, a Fase B não

Cenário RAG, prompt de **2.040 tokens** contados pelo motor, nonce novo em cada
execução, 2 execuções:

| Fase A — PP, 2.040 tokens | execução 1 | execução 2 |
| :--- | ---: | ---: |
| TTFT | 226,60 s | 229,25 s |
| prefill por token | 111 ms | 112 ms |
| Geração | 1,91 tok/s | 1,90 tok/s |

Dois fatos que só o prompt longo revela:

1. **O prefill fica mais barato por token quanto maior o prompt** — 111 ms/token
   com 2.040 tokens contra 162 ms/token com 47. O batch amortiza.
2. **A geração cai para menos da metade com contexto longo**: 1,90 tok/s contra
   4,00. A atenção sobre 2.040 tokens de KV custa caro, e o KV está repartido
   entre os ranks. Nenhuma medição anterior mostrava isso, porque todas usavam
   prompt curto. **Para um cenário de RAG esse número pesa mais que o
   prefill**, que se paga uma vez.

> **Falta a Fase B com prompt longo.** A sessão do AWS Academy expirou no meio
> da troca de fase, com a Fase A já desligada e a Fase B ainda não subida. Nada
> se perdeu em disco: o `.m` de 17 GiB e os binários compilados continuam em
> `/models` de cada nó, então retomar é `sh aplicar.sh` e
> `N=2 TOKENS=2000 sh ../medir.sh`.
>
> Até fechar, a comparação de prefill entre as duas engines segue **em aberto**:
> os ~132 ms/token do `dllama` foram medidos com prompt de 28 tokens, e a Fase A
> mostrou que esse número muda com o tamanho do prompt.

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

## Sobre o prefill do `dllama`: o que continua valendo

Os ~132 ms/token do `dllama` **não** vinham de cache (o `NaiveCache` não acerta
prompt repetido), então esse número sobreviveu à correção. O que caiu foi o
termo de comparação: contra os 162 ms/token reais do `llama.cpp`, as duas
engines ficam **na mesma ordem de grandeza no prefill**, não a 12× de distância.

Vale registrar que não é por falta de batch: o `dllama` faz prefill em lote e o
default é `--nbatches 32` (`src/app.cpp`). `--nbatches` segue como o botão a
mexer, agora sem a urgência que o 12× inventado sugeria.

A matriz de decisão por cenário fica em aberto até o prompt longo fechar nas
duas fases.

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

### O cliente desiste antes do motor: 120 s sem chunk

Medir prompt longo em CPU quebrou no **cliente**, não no motor. O
`langchain-openai` aborta um stream que fique 120 s sem chunk
(`StreamChunkTimeoutError`), e um prefill de 2.040 tokens leva ~226 s **antes**
do primeiro token. O motor estava trabalhando normalmente; o LangGraph devolvia
`Internal Server Error`.

O Deployment do LangGraph agora leva
`LANGCHAIN_OPENAI_STREAM_CHUNK_TIMEOUT_S=1800` ([`../fase2/20-langgraph.yaml`](../fase2/20-langgraph.yaml)).
1800 s em vez de desligar (`None`): continua pegando conexão de fato morta.

É um default pensado para GPU. Em inferência em CPU, TTFT de minutos é normal,
e qualquer camada de cliente no caminho precisa ser revista com isso em mente.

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

- **Prompt longo (RAG)** na Fase B, para fechar a tabela: a Fase A já deu
  111 ms/token de prefill e queda da geração para 1,91 tok/s.
- **Cache de prefixo como medida à parte.** O reaproveitamento de KV do
  `llama-server` é uma vantagem real em uso real (chat multi-turno com system
  prompt longo), e o `dllama` só o tem para conversa que cresce. Isso merece
  ser medido *como feature*, agora que não contamina mais a medição de prefill.
- **`--nbatches`**, botão intocado da Fase B.
- **Baseline de 1 nó** para dimensionar o ganho absoluto das duas.
- **`node4` ocioso**: medir TP em 2 nós daria o escalonamento (2 → 4) e diria
  se vale quebrar o layout de disco para usar os 4 nós "certos".
