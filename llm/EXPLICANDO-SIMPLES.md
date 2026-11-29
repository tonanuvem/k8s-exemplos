# Explicando como para uma criança de 10 anos

Tudo o que este projeto mediu, sem jargão. Os números são os mesmos do
[`README.md`](README.md) — só as palavras mudam.

## As peças do jogo

**O modelo é um cérebro de robô que lê e escreve.** Uns são pequenos e rápidos,
outros são grandes e sabem mais. O tamanho se mede em *parâmetros*, que são
como botõezinhos de ajuste: `Qwen3-1.7B` tem 1,7 bilhão de botões,
`gpt-oss-120b` tem 120 bilhões.

**Nossos computadores são pequenos.** Temos 7 máquinas iguais, e cada uma tem:

- **2 mãos** para fazer conta (são os "núcleos de CPU"). Só duas. Nada de GPU,
  que é a mão super-rápida que as empresas grandes usam.
- **uma mesa de 16 GB** onde o cérebro do robô precisa caber inteiro (é a RAM).

**E aqui está o problema do projeto:** o `gpt-oss-120b` ocupa **59 GB**. Ele
não cabe em nenhuma mesa de 16 GB. Então ou a gente desiste dele, ou **junta
várias mesas**.

## As duas maneiras de juntar as mesas

### Pipeline paralelo (PP) = linha de montagem de bolo

Imagine 4 crianças fazendo um bolo: a primeira quebra os ovos, passa para a
segunda, que mistura a farinha, passa para a terceira… **Cada pedaço do cérebro
fica numa máquina diferente, e o pensamento passa de uma para a outra, em fila.**

- **Vantagem:** você pode usar **quantas máquinas quiser** — 5, 6, 7. É assim
  que o `gpt-oss-120b` de 59 GB consegue rodar: espalhado em 6 mesas.
- **Desvantagem:** enquanto a segunda criança mistura, as outras três estão
  paradas esperando. A gente mediu: **cada máquina trabalha só uns 20% do
  tempo.**

### Tensor paralelo (TP) = quatro crianças fazendo a MESMA conta junto

Agora imagine uma multiplicação gigante no quadro. Em vez de passar o papel
adiante, **as 4 crianças fazem cada uma um pedacinho da mesma conta, ao mesmo
tempo**, e no fim juntam os resultados.

- **Vantagem:** todas trabalham juntas, o tempo todo. Fica **mais rápido**:
  5,79 contra 4,01 "palavras por segundo" no mesmo modelo.
- **Desvantagem 1:** só funciona com 2, 4 ou 8 máquinas. **Nunca 5 ou 6** — e
  8 máquinas a gente não tem. Por isso o modelo de 59 GB **não roda deste
  jeito**.
- **Desvantagem 2:** elas precisam conversar muito entre si, e conversar pela
  rede é lento.

> **Uma palavra sobre velocidade.** Quando a gente diz "7,58 tok/s", é mais ou
> menos **5 ou 6 palavras por segundo** (um *token* é um pedaço de palavra).
> Para comparar: você fala umas 2 ou 3 palavras por segundo. Então 7,58 é
> **mais rápido do que você fala**, e 1,94 é mais devagar — é alguém digitando
> com um dedo só.

## Os seis cérebros que testamos, e onde cada um se deu bem

| cérebro | tamanho | velocidade | onde ele **ganhou** |
| :--- | ---: | ---: | :--- |
| **`Qwen3-1.7B`** | 1 GB | **7,58** palavras/s | **A sala de aula.** É o campeão quando muita gente pergunta junto |
| `Qwen3-4B` | 2,3 GB | 3,44 | O meio-termo: duas vezes mais devagar, um pouco mais esperto |
| `Qwen3-8B` | 4,7 GB | 1,90 | **Não ganhou nada.** Grande demais para ser rápido, pequeno demais para ser esperto |
| `gemma-4-12B` | 6,5 GB | 1,26 | **Não ganhou nada**, e foi ele que ensinou a lição mais importante (abaixo) |
| **`Qwen3-30B-A3B`** | 17 GB | **5,79** | **Texto comprido.** Resumir 3 páginas, corrigir um trabalho |
| **`gpt-oss-120b`** | **59 GB** | 1,94 | **O impossível.** É o único que precisa de 6 máquinas para existir |

### O truque do `Qwen3-30B-A3B`: a biblioteca de 30 volumes

Olhe a tabela de novo: o `Qwen3-30B-A3B` tem **17 GB** e é **mais rápido** que
o `Qwen3-8B`, que tem só 4,7 GB. Como é que o maior é mais rápido?

Porque ele é uma **biblioteca com 30 volumes, e para cada pergunta ele só abre
3**. Chama-se "mistura de especialistas": é um grupo de 30 especialistas em que
só 3 respondem cada pergunta. Ocupa a mesa inteira, mas pensa rápido.

**Essa é a régua que a gente descobriu:** a velocidade não depende do tamanho
do arquivo, depende de **quantos botões ele usa de cada vez**. A régua previu a
velocidade de 4 cérebros antes de a gente baixar qualquer um deles, e acertou
nos 4 — o `gemma` foi previsto em 1,25 e mediu 1,26.

## O melhor caso para cada situação

### 1. Muita gente perguntando ao mesmo tempo (a sala de aula)

**Melhor: 4 cópias do `Qwen3-1.7B`, uma em cada máquina.**

Aqui não se junta mesa nenhuma! Em vez de **um** cérebro grande espalhado em 4
máquinas, são **4 cérebros pequenos**, um por máquina, cada um atendendo um
aluno. É igual a ter 4 atendentes em vez de um atendente muito inteligente.

> **Exemplo:** quatro alunos perguntam "o que é um pod?" ao mesmo tempo.
> Resposta completa em **41 segundos** para cada um, e a primeira palavra
> aparece em **1,9 segundo**. Cada aluno é atendido como se estivesse sozinho.

E se fosse o cérebro grande espalhado? **6,9 vezes mais devagar**, e o último
aluno da fila esperaria quase **1 minuto** só para ver a primeira palavra.

### 2. Um texto comprido para resumir

**Melhor: `Qwen3-30B-A3B` em tensor paralelo (4 máquinas).**

> **Exemplo:** colar 3 páginas e pedir um resumo. Com tensor paralelo:
> **5 minutos**. Com pipeline paralelo: 5 min 52 s. E quanto mais comprido o
> texto, **maior a diferença** — num texto de 12 páginas o tensor paralelo fica
> quase **4 vezes** na frente.

### 3. Um cérebro que não cabe em 4 mesas

**Melhor (e único): `gpt-oss-120b` em pipeline paralelo, 6 máquinas.**

Aqui o PP não é "o melhor": é **o único que existe**. O tensor paralelo exige
2, 4 ou 8 máquinas, e 6 não é nenhum desses números.

> **A reviravolta engraçada do projeto:** o jeito que **perdeu** todas as
> corridas de velocidade é o único que consegue rodar o cérebro maior. Ou seja:
> **tensor paralelo é mais rápido, pipeline paralelo alcança mais longe.**

E a gente descobriu que 6 máquinas não era exagero: era necessidade. O pedaço
que fica na primeira máquina é **maior que os outros** (11,5 GB contra 9,9), e
com 5 máquinas esse pedaço estouraria a mesa.

### 4. Um cérebro que já cabe numa máquina só

**Melhor: deixe numa máquina só. NÃO espalhe.**

Essa foi a maior surpresa. Espalhar um cérebro que já cabe **piora**:

| `gemma-4-12B` | em 1 máquina | em 4 máquinas |
| :--- | ---: | ---: |
| velocidade | **1,26** | 0,90 (**−29%**) |

> **Por quê?** É como quatro pessoas tentando carregar uma caixa pequena: elas
> se atrapalham, e o tempo que gastam combinando quem pega qual lado é maior do
> que o que ganham por serem quatro. Aqui, o "combinar" é a conversa pela rede.

**A regra que saiu disso:** junte máquinas só quando o cérebro **não couber**.
Nunca para ir mais rápido.

---

## O teste de verdade que falta: o porteiro que escolhe a porta

Até aqui a gente testou um cérebro de cada vez. O teste que falta é o que
acontece numa aula de verdade, onde as perguntas são **misturadas** — umas
curtas, umas compridas — e alguém tem de decidir para onde manda cada uma.

Esse alguém é o **roteador**. Pense nele como o **porteiro de um prédio com
duas portas**:

```
                            ┌─ PORTA RÁPIDA ────────────────────────┐
  pergunta curta  ────────► │  2 cópias de Qwen3-1.7B               │
  "o que é um pod?"         │  nós 1 e 2, uma cópia em cada         │
                            │  sem juntar mesa nenhuma              │
                            └───────────────────────────────────────┘
   ┌──────────┐
   │ PORTEIRO │
   └──────────┘
                            ┌─ PORTA ESPERTA ───────────────────────┐
  pergunta comprida ──────► │  Qwen3-30B-A3B, nós 3 a 6             │
  "resuma este texto"       │  RODADA A: tensor paralelo            │
                            │  RODADA B: pipeline paralelo          │
                            └───────────────────────────────────────┘
```

**O porteiro decide por duas coisas baratas:** o tamanho da pergunta e se ela
pede código. Ele **não** usa outro cérebro para decidir — isso gastaria uma
terceira máquina.

### Como o teste roda

30 perguntas em 5 minutos, chegando aos poucos (como numa aula de verdade, não
todas no mesmo segundo). **Todas do mesmo tamanho: uma página**, mais ou menos
uma folha de caderno.

Por que todas iguais? Porque as outras duas medidas já foram feitas e
encerradas: 3 páginas levam 2 minutos e meio, 12 páginas levam 24 minutos. Não
dá para usar numa aula, e medir de novo não muda. Uma página é o maior tamanho
que ainda cabe numa aula — e, de bônus, com todas do mesmo tamanho a
comparação fica limpa: o que sobrar de diferença é diferença da **tarefa**, não
do tamanho do papel.

Isso muda o porteiro. Ele não pode mais olhar o tamanho do papel para decidir,
porque agora é sempre o mesmo. Ele tem de olhar **o que está sendo pedido**:
quem pede um pedaço de código vai para a porta esperta, quem pede explicação ou
resumo vai para a rápida. Das 30 perguntas, 10 pedem código — **uma em cada
três** vai pela porta esperta.

A mesma bateria roda duas vezes: uma com a porta esperta em **tensor
paralelo**, outra em **pipeline paralelo**. O que se mede: quanto cada aluno
esperou, quem esperou mais, e quantas perguntas o porteiro mandou para a porta
errada.

### A pegadinha da conta de máquinas

E aqui está a parte boa, que só aparece quando a restrição de CPU é de verdade:

| | tensor paralelo | pipeline paralelo |
| :--- | ---: | ---: |
| máquinas para a porta esperta | **4** | **5** (4 pedaços + 1 maestro) |
| sobra para a porta rápida | 2 cópias | **1 cópia** |

**Escolher pipeline paralelo custa metade da porta rápida.** O PP precisa de
uma máquina extra só para ser o maestro que organiza a fila dos pedaços, e nós
só temos 7. Não é um detalhe de configuração — é uma máquina a menos atendendo
alunos.

### A previsão, registrada antes de medir

Neste projeto a previsão é sempre escrita **antes** do resultado, senão não dá
para saber se a gente acertou ou se inventou a explicação depois.

**Previsão: o tensor paralelo ganha este teste — mas por pouco.** Com uma em
cada três perguntas indo para a porta esperta, a fila dela quase nunca tem mais
de uma pessoa, e sem fila o que importa é velocidade pura, que é onde o TP
ganha. A única vantagem do PP (ele divide a espera entre quem está na fila,
porque atende 4 pessoas ao mesmo tempo) **não serve para nada se não houver
fila**.

**E a previsão de onde isso vira:** acima de ~40% de perguntas difíceis a fila
da porta esperta passa a ter 3 ou mais pessoas, e aí o PP começa a ganhar — não
por ser rápido, mas por ser **justo**. A gente já mediu essa diferença isolada:
com 4 pessoas na fila, a pior espera pela primeira palavra é de **23,8 s no PP
contra 58,9 s no TP**.

E é aqui que a previsão fica desconfortável, o que é melhor dizer antes:
**uma em três é 33%, e a virada prevista é em 40%.** A margem é fina. Antes,
quando a conta era 20%, a previsão era tranquila; com a pergunta de uma página
ela passou a ser uma aposta de verdade. Se o PP ganhar, não foi surpresa — foi
a fronteira estar mais perto do que parecia.

Se o resultado for diferente disso, a explicação está errada e vale mais que o
acerto.

---

## E comparando com o mercado? (Opus 4.5, com GPU, na nuvem)

A referência é o `Claude Opus 4.5` em modo raciocínio: **46 palavras por
segundo**, rodando em GPU na nuvem. Não é o mais rápido do mercado — é um que
as pessoas usam para trabalho de verdade e que é considerado *lento* pelos
padrões de lá. A comparação justa é essa, porque o objetivo nunca foi ganhar
corrida.

| o que você pede | **nós** (o melhor caso) | **Opus 4.5** | diferença |
| :--- | ---: | ---: | ---: |
| uma pergunta curta | **41 s** | 17 s | **+24 segundos** |
| um texto de 3 páginas | 2 min 26 s | 18 s | +2 min 9 s |
| um texto de 12 páginas | 24 minutos | 19 s | +23 min 50 s |

### A bicicleta e o carro

É como ir de bicicleta em vez de carro.

**Para a padaria da esquina, a bicicleta chega quase junto — e às vezes sai
primeiro.** Isso é literal: a nossa primeira palavra aparece em **1,8 segundo**
e a do Opus demora de **10 a 17 segundos**, porque ele *pensa* antes de começar
a escrever. Quem está vendo a tela vê o nosso começar antes. Só que depois ele
escreve 6 vezes mais rápido e termina primeiro. Resultado: **24 segundos de
diferença numa pergunta de aula.** Para um assistente que responde dúvida de
exercício, 24 segundos é aceitável.

**Para ir até outra cidade, o carro chega e você ainda está pedalando.** Num
texto de 12 páginas são **24 minutos contra 19 segundos** — 76 vezes mais
devagar. Isso não é "um pouco pior", é outro tipo de coisa. Então esse caso
simplesmente **não é para esta infraestrutura**.

### Por que a diferença explode com o texto comprido

Porque o cérebro faz **duas** coisas diferentes:

1. **Ler o que você mandou** (chama-se *prefill*). É conta bruta sobre o texto
   inteiro, e é aqui que a GPU abre vantagem enorme.
2. **Escrever a resposta**, uma palavra por vez.

Numa pergunta curta quase não há nada para ler, então a diferença é só na
escrita: 2,4 vezes. Num texto de 12 páginas, **só ler leva de 17 a 24
minutos** — e nenhuma das duas maneiras de juntar máquinas resolve isso. É o
maior custo do projeto, e é o que a próxima fase vai atacar
([`PLANO.md`](PLANO.md), Fase J).

## O resumo do resumo

| situação | melhor escolha | quanto pior que o mercado |
| :--- | :--- | :--- |
| aula, pergunta curta | 4 cópias do `Qwen3-1.7B` | **+24 s** — dá para usar |
| resumir um texto | `Qwen3-30B-A3B` em **tensor paralelo** | +2 min — dá para usar com paciência |
| cérebro de 59 GB | `gpt-oss-120b` em **pipeline paralelo** | +3 min — vale como demonstração |
| texto de 12 páginas | nenhuma | +24 min — **não use** |
| cérebro que já cabe | **uma máquina só** | espalhar piora até 29% |

## O que eu simplifiquei aqui

Para ser honesto com quem ler isto e depois ler os números de verdade:

- "palavras por segundo" não é exato: a medida real é *tokens* por segundo, e
  um token é um pedaço de palavra. Serve para comparar, não para contar.
- "o PP só trabalha 20% do tempo" é a leitura de um número de uso de CPU
  (~0,4 de 2 núcleos), não um cronômetro.
- O `Opus 4.5` tem duas medições publicadas da mesma fonte que discordam
  (TTFT de 10,6 e de 17,7 s). Usei a mais rápida, que é a que **nos** prejudica.
- As portas do teste de roteamento ainda **não foram medidas**: a previsão está
  escrita acima justamente para poder estar errada.
