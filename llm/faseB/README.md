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

Os 162 ms/token que saíram disso confirmam, por outro caminho, os **212
ms/token** que a Fase A havia registrado e que eu havia "corrigido" por engano.
O número original estava certo; a correção é que estava errada. A tabela abaixo
é toda medida já com o nonce.

> **Regra:** toda medição de prefill tem de dizer o que fez contra o cache.
> Sem isso, você mede a política de cache da engine — que é uma coisa real e
> útil, mas não é prefill, e é diferente em cada engine.

## A tabela final: TP ganha nas duas pontas, e ganha mais no RAG

Tudo abaixo com **nonce novo em cada execução** e `prompt_tokens` contado pelo
próprio motor. 3 execuções no prompt curto, 2 no longo.

| | PP — Fase A | TP — Fase B | |
| :--- | ---: | ---: | :--- |
| **prefill**, ~46 tokens | 162 ms/token | **111 ms/token** | TP 1,5× |
| **prefill**, 2.040 tokens | **111 ms/token** | 118 ms/token | empate |
| **geração**, prompt curto | 4,01 tok/s | **5,79 tok/s** | TP +44% |
| **geração**, 2.040 tokens | 1,91 tok/s | **4,93 tok/s** | **TP 2,6×** |

Execuções individuais:

```
PP curto (47 tok)    ttft 7.20 / 7.75 / 7.90 s      tps 4.03 / 3.99 / 4.00
PP longo (2040 tok)  ttft 226.60 / 229.25 s         tps 1.91 / 1.90
TP curto (45 tok)    ttft 4.55 / 5.20 / 5.25 s      tps 6.97 / 5.50 / 4.90
TP longo (2040 tok)  ttft 240.29 / 238.10 s         tps 5.55 / 4.30
```

**No prefill as duas empatam.** PP melhora muito com o tamanho do lote (162 →
111 ms/token), TP fica plano (111 → 118). Nada que se pareça com o "12×" que a
primeira medição inventou.

**Na geração TP ganha, e o que decide é como cada uma degrada com contexto:**

| | prompt curto | 2.040 tokens | 7.959 tokens |
| :--- | ---: | ---: | ---: |
| PP | 4,01 tok/s | 2,03 tok/s | **0,71 tok/s** |
| TP | 5,79 tok/s | 4,93 tok/s | **2,75 tok/s** |
| vantagem TP | 1,44× | 2,4× | **3,9×** |

Em pipeline, a atenção sobre um KV longo atravessa os ranks em sequência. Em
tensor parallelism cada nó tem sua fatia do KV e calcula em paralelo. O 8k,
medido depois, fechou a questão: as **duas** desabam com contexto (TP −53%,
PP −82%), mas a vantagem relativa do TP **cresce monotonicamente**. Ver os
números completos em [`../DESCRICAO.md`](../DESCRICAO.md), seção "Resultados da
bateria de 28/11".

**Isso inverte a matriz de decisão que eu havia publicado.** A versão errada
dizia "TP para geração, PP para RAG". O RAG é justamente onde TP ganha mais:
2,6× na geração, com o prefill empatado. Não há cenário medido em que PP
ganhe.

> Ressalva de variância: o prompt curto gera 45 a 70 tokens, e `tps` é
> calculado sobre isso — daí o 6,97 contra o 4,90 na mesma bateria da Fase B.
> O prompt longo é mais estável, e é também o cenário que o plano quer.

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

### Não é a rede: medido, e não deduzido

A primeira versão desta seção dizia que "o ganho para em 44% e não em 4× porque
TP sincroniza a cada camada e a rede come o resto". **Isso é falso**, e três
medições derrubam:

1. **Contadores do Nitro zerados.** O `r5.large` tem "Up to 10 Gbps" por
   *burst*, com crédito: saturar de forma contínua derruba para ~0,74 Gbps de
   baseline. Mas isso não é estimativa — o driver ENA mantém contadores, e
   depois de uma bateria inteira de inferência em TP:

   ```
   node1:  bw_in_allowance_exceeded: 0    bw_out_allowance_exceeded: 0
           pps_allowance_exceeded: 0
   ```

   Nenhum estouro. O crédito de rede nunca chegou perto de acabar.

2. **O volume é pequeno.** O `Qwen3-30B-A3B` tem hidden de 2.048 e 48 camadas.
   Em `q80`, a fatia que cada nó troca por camada é de ~0,5 KB, o que dá
   ~79 KB por token por nó. A 4,93 tok/s são **~3 Mbit/s** — contra os
   ~3.600 Mbit/s pod-a-pod medidos neste cluster. Três ordens de grandeza de
   folga.

3. **A latência também não fecha a conta.** RTT entre nós medido em
   **0,198 ms** (20 pacotes, mdev 0,016). Com 48 camadas, o piso de
   sincronismo é ~9,6 ms por token, contra ~200 ms de custo total do token:
   ~5%.

Então por que 4 nós computando em paralelo entregam 1,44× e não 4×? O que
sobra, e que **não foi isolado**, é a eficiência do fatiamento: dividir cada
matmul por 4 dá a cada nó um GEMM mais estreito, com pior aproveitamento de
vetorização e de cache, e são 48 barreiras de sincronismo por token em que
todos esperam o nó mais lento. A medição exclui a rede; não aponta o culpado.

> **Consequência para o plano de testes:** o teste de **concorrência** (1, 2 e
> 4 requisições simultâneas) deixou de ser um item de rotina e passou a ser o
> mais interessante que falta. Em PP cada rank fica em ~0,4 núcleo porque o
> token atravessa os nós em sequência — há CPU ociosa suficiente para atender
> várias requisições ao mesmo tempo, que é justamente o que um pipeline faz
> bem. É plausível que PP **vire o jogo em concorrência**, e isso inverteria a
> recomendação para sala de aula, onde 30 alunos perguntam juntos.

O [`rede.sh`](../rede.sh) reproduz as medições 1 e 3 sem precisar de chave SSH
(pod com `hostNetwork`, senão o `ethtool` veria a veth do CNI e não a ENA).

## Sobre o prefill do `dllama`: o que continua valendo

Re-medido com nonce, o prefill do `dllama` dá **111 ms/token** com 45 tokens e
**118 ms/token** com 2.040 — praticamente plano. Já o `llama.cpp` vai de 162
para 111 ms/token no mesmo intervalo: o lote dele amortiza, o do `dllama` quase
não. Com 2.040 tokens as duas empatam.

O `--nbatches` (default 32, `src/app.cpp`) segue como o botão a mexer, agora
sem a urgência que o 12× inventado sugeria: o que se ganharia ali é prefill
empatado virando prefill vencido, não um fator de 12.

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

- **Cache de prefixo como medida à parte.** O reaproveitamento de KV do
  `llama-server` é uma vantagem real em uso real (chat multi-turno com system
  prompt longo), e o `dllama` só o tem para conversa que cresce. Isso merece
  ser medido *como feature*, agora que não contamina mais a medição de prefill.
- **`--nbatches`**, botão intocado da Fase B. É onde o prefill empatado poderia
  virar prefill vencido.
- **Baseline de 1 nó** para dimensionar o ganho absoluto das duas.
- ~~Contexto ainda maior (8k)~~ — **medido**: a vantagem do TP sobe para 3,9×
  em 7.959 tokens. Falta 16k de prompt, mas 8k já custa de 17 a 24 min até o
  primeiro token, então o limite prático chegou antes do limite técnico.
- **`node4` ocioso**: medir TP em 2 nós daria o escalonamento (2 → 4) e diria
  se vale quebrar o layout de disco para usar os 4 nós "certos".
