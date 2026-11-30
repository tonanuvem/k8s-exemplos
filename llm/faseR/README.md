# Fase R-1 — o orçamento de contexto, medido


> **A Fase R-2 (RAG de verdade, com embedder e busca) esta em
> [`README-R2.md`](README-R2.md).** Esta pagina e a R-1: o orcamento de
> contexto, medido sem infraestrutura nova.
**A pergunta:** quantas páginas o RAG consegue consumir num tempo viável.

**Ela não é sobre a janela de contexto do modelo.** É sobre o **prefill**, que
custa milissegundos por token. Recuperar o trecho certo é outra pergunta (R-2,
com embedder); esta é só de relógio, e por isso não precisa de embedder, nem de
banco vetorial, nem de corpus de verdade.

Medido em 30/11/2026, `temperature=0`, **nonce no início de cada prompt**.

## O resultado

| páginas | tokens | `Qwen3-1.7B` 1 nó | marginal | `Qwen3-30B-A3B` TP 4 nós | marginal |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 650 | 28,0 s | — | 113,1 s | — |
| 2 | 1.300 | 56,0 s | 43 ms/tok | 218,7 s | 162 ms/tok |
| 4 | 2.600 | 123,7 s | 52 ms/tok | 469,9 s | 193 ms/tok |
| 8 | 5.200 | 304,1 s | 69 ms/tok | **1.104,8 s** | **244 ms/tok** |

**A previsão registrada era crescimento linear. Ela falhou, e o motivo é
conhecido:** a atenção é O(n²), então o custo por token sobe com o tamanho do
prompt — **60% no nó único e 50% no tensor paralelo** entre a primeira e a
última medida. Aparecer igual em duas topologias tão diferentes é o que torna
o achado forte.

**Consequência de método:** a régua de "ms por token" deste projeto é uma
**linearização local**, válida perto do tamanho em que foi calibrada. Toda
extrapolação para contexto grande feita com ela subestima.

## O custo fixo do tensor paralelo

Ajustando `TTFT = fixo + n × taxa` pelos dois primeiros pontos:

| | custo fixo | por token |
| :--- | ---: | ---: |
| `Qwen3-1.7B`, 1 nó | **0,0 s** | 43 ms |
| `Qwen3-30B-A3B`, TP 4 nós | **7,5 s** | 162 ms |

Os 7,5 s são o sincronismo da topologia, pagos antes do primeiro token.

**E uma divergência que fica registrada, não resolvida:** a tabela de
referência do projeto traz **111 ms/token** para esse motor, medido na Fase B.
Hoje deu **162 a 244**. A suspeita mais forte é contaminação do arranjo de
produção — o root do TP divide o node5 com o n8n (2 containers) e três
LangGraph, e em tensor paralelo cada token espera o nó mais lento **a cada
camada**, então carregar o node5 atrasa o grupo inteiro. Não está confirmado:
exigiria medir com o node5 limpo.

## O orçamento, que é a resposta da pergunta

Somando 150 tokens de resposta:

| paciência do aluno | `Qwen3-1.7B` | `Qwen3-30B-A3B` TP |
| :--- | ---: | ---: |
| 2 minutos | **~3 páginas** | **zero** — uma só custa 2 min 23 s |
| 5 minutos | ~7 páginas | ~2 páginas |
| 10 minutos | ~8 páginas | ~4 páginas |

A previsão de ontem, feita por extrapolação linear, dizia 3,2 e 1,2 páginas em
dois minutos. **O rápido se sustentou; o esperto não entrega nem uma página.**

## A Fase J se mediu sozinha

A primeira rodada foi escrita **sem nonce**, e por isso mediu cache em vez de
contexto: os prompts de 1, 2, 4 e 8 páginas eram extensões uns dos outros e o
`llama-server` reaproveitou o KV. O sintoma foi 2 páginas custarem 29,5 s
contra 27,6 s de 1 página — quase de graça. É a mesma armadilha que o
cabeçalho do [`medir.sh`](../medir.sh) descreve desde a Fase A.

A rodada errada virou dado: comparada com a certa, dá o ganho do cache.

| páginas | com cache | com nonce | economia |
| ---: | ---: | ---: | ---: |
| 2 | 29,5 s | 56,0 s | **47%** |
| 4 | 74,3 s | 123,7 s | **40%** |
| 8 | 201,1 s | 304,1 s | 34% |

## O que esta fase NÃO mede

**Qualidade com contexto longo.** As N páginas são o mesmo corpus repetido,
então a pergunta ("quantas reclamações de cobrança aparecem?") não tem resposta
bem definida — o modelo devolveu 4, 2 e 3 conforme o tamanho. Para relógio isso
é irrelevante; para acerto, a rodada não diz nada, e não vale fingir que diz.

As medições cruas estão em [`medicoes/`](medicoes/).