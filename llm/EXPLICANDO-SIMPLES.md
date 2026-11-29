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

## O teste de verdade que falta: o balcão e a caixinha

Até aqui a gente testou um cérebro de cada vez. Numa escola de verdade chegam
**duas coisas bem diferentes**:

**1. Perguntas rápidas.** "Quanto é 15% de 80?", "o que significa HTTPS?",
"esse comentário é elogio ou reclamação?". Quem perguntou está ali, olhando a
tela, esperando. Isso é um **balcão de atendimento**: você pergunta e a
resposta sai na hora.

**2. Textos de uma página para avaliar.** Um monte de comentários que as
pessoas escreveram na internet sobre a loja, ou um e-mail comprido de um
cliente reclamando de cobrança. Alguém tem de ler, entender e dizer: "isto é
cobrança duplicada, é urgente, e este outro aqui vai pro jurídico hoje". Isso é
uma **caixinha de pedidos**: você deixa o papel na caixinha, pega um número, e
vai fazer outra coisa. A resposta chega depois.

### E aqui está a sacada

**A mesma lentidão que era um problema no balcão não é problema nenhum na
caixinha.**

Avaliar um e-mail de uma página leva **1 min 43 s** com o cérebro esperto.
Esperar 1 min 43 s olhando a tela é insuportável. Deixar na caixinha e voltar
depois é perfeitamente normal — é assim que funciona a fila do banco, a
lavanderia, o conserto do sapato. Ninguém fica parado na frente da lavanderia
olhando a roupa girar.

O número não mudou. **Mudou o que a gente faz enquanto espera.**

### E isso devolve o emprego do porteiro

No desenho anterior deste plano, TODA pergunta tinha uma página e todo mundo
esperava. Com isso o porteiro ficou sem função: se todas as perguntas têm o
mesmo tamanho, ele não tem como escolher nada. Agora:

```
                            ┌─ BALCÃO (responde na hora) ───────────┐
  pergunta curtinha ──────► │  cópias de Qwen3-1.7B, uma por mesa   │
  "quanto é 15% de 80?"     │  primeira palavra em 2,4 s            │
                            │  resposta inteira em 16 s             │
                            └───────────────────────────────────────┘
   ┌──────────┐
   │ PORTEIRO │  mede o tamanho do papel. É só isso.
   └──────────┘
                            ┌─ CAIXINHA (responde depois) ──────────┐
  uma página inteira ─────► │  Qwen3-30B-A3B em 4 mesas             │
  "avalie estes            │  1 min 43 s por item                  │
   comentários"             │  35 itens por hora                    │
                            │  RODADA A: tensor  RODADA B: pipeline │
                            └───────────────────────────────────────┘
```

O porteiro mede o tamanho do papel e pronto: **pergunta curtinha vai pro
balcão, página inteira vai pra caixinha.** Não precisa de um terceiro cérebro
para decidir — e um cérebro só para decidir gastaria uma máquina inteira.

### O que cada lado tem de ser bom

| | **balcão** | **caixinha** |
| :--- | :--- | :--- |
| o que importa | a resposta aparecer **rápido** | **quantos itens por hora** |
| o número que manda | 2,4 s para a primeira palavra, 16 s no total | 58 itens/h com o cérebro pequeno, 35 com o esperto |
| o que **não** importa | — | quando aparece a primeira palavra: ninguém está olhando |

E tem um bônus: **a caixinha é o primeiro lugar onde o cérebro gigante de 59 GB
serve para alguma coisa.** Ele leva 5 min 39 s por item, uns 11 itens por hora.
Num balcão, ninguém aguentaria. Numa caixinha que roda de madrugada, está ótimo.

### A reviravolta: a caixinha trocou quem ganha

Lembra que o pipeline paralelo (a linha de montagem) tinha uma vantagem? Ela
era esta: quando tem **fila de gente esperando**, ele atende quatro pessoas
por vez, então todos esperam um pouquinho em vez de um esperar muito. Isso é
ser **justo**.

Só que agora ninguém está esperando na fila da caixinha. Deixaram o papel e
foram embora. **Ser justo com quem não está esperando não vale nada.** O que
sobra para comparar é só uma coisa: quantos itens por hora. E nisso o tensor
paralelo faz um pouquinho mais.

Então a previsão virou duas vezes neste plano, e as duas vezes por causa do
**formato do produto**, nunca por causa da máquina:

| desenho | quem eu previa que ganha | por quê |
| :--- | :--- | :--- |
| todos esperando, 1 em 3 perguntas difíceis | **pipeline** | a fila da porta difícil enche, e ser justo passa a valer |
| **balcão + caixinha** | **tensor** | na caixinha ninguém espera, e ser justo deixou de valer |

### A pegadinha da conta de máquinas

| | tensor paralelo | pipeline paralelo |
| :--- | ---: | ---: |
| máquinas para a caixinha | **4** | **5** (4 pedaços + 1 maestro) |
| sobra para o balcão | **2 cópias** | **1 cópia** |

**Escolher pipeline para a caixinha corta o balcão pela metade.** O PP precisa
de uma máquina extra só para ser o maestro que organiza os pedaços, e são
**seis** máquinas de trabalho — a sétima, o chefe do cluster, não atende
ninguém de propósito. Não é detalhe de configuração: é metade do atendimento
do balcão, onde tem gente esperando de verdade.

### A previsão, registrada antes de medir

Neste projeto a previsão é sempre escrita **antes** do resultado, senão não dá
para saber se a gente acertou ou se inventou a explicação depois.

**Previsão: o tensor paralelo ganha**, por dois motivos somados — faz mais
itens por hora na caixinha, e deixa uma cópia a mais no balcão, que é onde tem
gente olhando a tela.

**O que derrubaria essa previsão:** se a caixinha for usada com muita gente
mandando ao mesmo tempo o tempo todo, a fila pode crescer mais rápido do que
esvazia. Aí o que importa deixa de ser "quantos por hora" e passa a ser "a fila
dá conta?" — e o pipeline, que atende quatro por vez, pode levar a melhor. O
limite está medido: **35 itens por hora é o teto do cérebro esperto.** Se
chegar mais que isso, a fila só cresce, e nenhuma escolha de máquina conserta.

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

| situação | onde atende | melhor escolha | quanto custa a espera |
| :--- | :--- | :--- | :--- |
| pergunta curta, gente olhando a tela | **balcão** | cópias do `Qwen3-1.7B` | 16 s, e a 1ª palavra em 2,4 s |
| avaliar comentários ou e-mail de 1 página | **caixinha** | `Qwen3-30B-A3B` em tensor paralelo | 1 min 43 s por item, 35 por hora |
| a mesma coisa, mas barato | **caixinha** | `Qwen3-1.7B` | 1 min 2 s por item, 58 por hora — **se a qualidade der** |
| usar o cérebro de 59 GB para algo | **caixinha**, de madrugada | `gpt-oss-120b` em pipeline | 5 min 39 s por item, 11 por hora |
| texto de 12 páginas | nenhum dos dois | nenhuma | 24 min por item — **não use** |
| cérebro que já cabe numa máquina | — | **uma máquina só** | espalhar piora até 29% |

E a comparação com o mercado, de uma linha: no **balcão** a diferença é de
**+24 s** numa pergunta curta, e dá para usar. Na **caixinha** a diferença nem
é a pergunta certa, porque ninguém está esperando — o que importa lá é se 35
itens por hora dão conta do que chega.

## O que eu simplifiquei aqui

Para ser honesto com quem ler isto e depois ler os números de verdade:

- "palavras por segundo" não é exato: a medida real é *tokens* por segundo, e
  um token é um pedaço de palavra. Serve para comparar, não para contar.
- "o PP só trabalha 20% do tempo" é a leitura de um número de uso de CPU
  (~0,4 de 2 núcleos), não um cronômetro.
- O `Opus 4.5` tem duas medições publicadas da mesma fonte que discordam
  (TTFT de 10,6 e de 17,7 s). Usei a mais rápida, que é a que **nos** prejudica.
- O balcão e a caixinha ainda **não foram medidos**: tudo acima vem de medições
  de um cérebro de cada vez, e a previsão de quem ganha está escrita
  justamente para poder estar errada.
- "58 itens por hora" é conta de 3.600 dividido pelo tempo de um item. Com
  muita gente mandando junto, o número cai — quanto, é o que a Fase L mede.
