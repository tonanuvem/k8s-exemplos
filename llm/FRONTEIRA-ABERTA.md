# A fronteira aberta, e o que ela custaria aqui

Leitura do `Comparison-AI-Models.pdf` (Artificial Analysis, capturado em
30/11/2026), cruzada com a régua deste projeto: **em CPU, a geração segue os
parâmetros ATIVOS, não o tamanho do arquivo** — régua que acertou quatro
previsões em quatro.

## O que o gráfico "Model Size (Open Weights Only)" diz

Os rótulos saem em duas linhas: total e **passivos**. A leitura se confirma
sozinha: `K2 Horizon 375B A23B` tem total 375 e passivos 352, logo **23B
ativos** — e o próprio nome diz `A23B`.

| modelo | total | ativos | % ativo | RAM em Q4 | cabe aqui? | tok/s previsto |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: |
| Kimi K3.1 Pro | 2.800B | 104B | 3,7% | 1.568 GB | **19× o cluster** | 0,13 |
| Mistral Large 4 | 1.050B | 52B | 5,0% | 588 GB | 7× | 0,27 |
| MiMo-V2.6-Pro | 1.020B | 42B | 4,1% | 571 GB | 7× | 0,33 |
| Tencent Hy4 | 774B | 50B | 6,5% | 433 GB | 5× | 0,27 |
| GLM-5.3 | 753B | 40B | 5,3% | 422 GB | 5× | 0,35 |
| Step 5 | 600B | 27B | 4,5% | 336 GB | 4× | 0,51 |
| Inkling 2 Small | 594B | 17B | 2,9% | 333 GB | 4× | 0,81 |
| DeepSeek V4.1 Flash | 552B | 16B | 2,9% | 309 GB | 4× | 0,86 |
| Beam 1.0 | 501B | 23B | 4,6% | 281 GB | 3× | 0,60 |
| K2 Horizon | 375B | 23B | 6,1% | 210 GB | 3× | 0,60 |
| ERNIE 5.5 Flash | 280B | 14B | 5,0% | 157 GB | **2×** | 0,99 |
| Nemotron 3.5 Super VL | 120B | denso? | — | 67 GB | cabe no cluster | 0,12 |
| Qwen3.8 27B | 27B | denso? | — | 15 GB | **cabe num nó** | 0,51 |

Os nossos, medidos:

| | ativos | tok/s **medido** |
| :--- | ---: | ---: |
| `Qwen3-1.7B` | 1,7B | 7,58 |
| `Qwen3-4B` | 4,0B | 3,44 |
| `Qwen3-30B-A3B` | 3,0B | 5,79 |
| `gpt-oss-120b` | 5,1B | 1,94 |

## Três insights, e um deles é a favor do lab

**1. A indústria convergiu para a arquitetura que este lab gosta.** Todos os
modelos de fronteira abertos são MoE com **3 a 6% de parâmetros ativos**. É
exatamente a forma que torna inferência em CPU viável, e é o que a Fase B
mostrou quando o MoE de 30B (3B ativos, 17 GiB em disco) ganhou do denso de
8B (4,68 GiB). O argumento do projeto envelheceu bem.

**2. Mas o total cresceu mais rápido do que a fração caiu.** 3% de 2.800B
ainda são 104B ativos. O menor ativo da lista são **14B**, contra os 5,1B do
nosso maior modelo. Estamos de 3 a 20× abaixo do menor da fronteira — e o
gargalo que nos barra **não é velocidade, é RAM**: o menor modelo da lista
precisa de 157 GB, quase o dobro do cluster inteiro.

**3. O número que vale uma aula.** O melhor modelo aberto de hoje (Kimi K3.1
Pro, índice 47 contra 65 do melhor proprietário) precisaria de **19 clusters
como o nosso só para caber na RAM** — e, se coubesse, responderia a 0,13
tok/s: uma resposta de 150 tokens em **19 minutos**.

## O que vale rodar aqui: nada da lista, mas uma coisa que ela sugere

**Nada dessa lista cabe.** Os dois que caberiam — `Nemotron 3.5 Super VL`
(120B) e `Qwen3.8 27B` — aparecem sem contagem de ativos no gráfico, o que
sugere densos; pela régua dariam 0,12 e 0,51 tok/s, inutilizáveis.

O que a lista **sugere** é outra coisa, e essa sim cabe:

> **A nossa régua nunca foi testada acima de 5,1B de ativos, e a fronteira
> começa em 14B.** Toda a tabela acima é extrapolação de 3× a 20× além do
> ponto medido mais alto.

Um **denso de ~14B** resolve isso com um nó e 8,5 GB de download:
`Qwen3-14B-Q4_K_M` cabe em 16 GiB, tem **14B ativos** — exatamente o regime do
menor modelo da fronteira — e custa uma bateria de ~15 min.

**Previsão registrada antes de medir:** pela régua, `13,8 ÷ 14 = 0,99 tok/s`;
pela escada densa medida (`Qwen3-8B` em 1,90), `1,90 × 8 ÷ 14 = 1,09`. A
previsão é **1,0 a 1,1 tok/s**. Se bater dentro de 10%, a tabela acima deixa
de ser extrapolação e vira projeção defensável, e a aula ganha o direito de
dizer quanto a fronteira custaria aqui. Se errar para baixo, a régua tem um
termo que só aparece em modelo grande, e isso é mais interessante ainda.

## O que esta leitura NÃO diz

Índice de inteligência não é a nossa medida: a Fase I mede acerto em 10
perguntas de duas rotas, com gabarito. Um modelo pode ter índice alto e falhar
no `sin-05` — aliás, **os três tamanhos que medimos falharam**. E os preços da
tabela ($/M tokens) são de API, não de CPU própria; a comparação de custo
deste projeto é `nós × relógio`, que não depende de tabela de preço.
