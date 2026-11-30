# Fase O — o `gpt-oss-120b` na rota assíncrona: serve para quê?

A Fase H respondeu **"roda?"** — roda, 59,03 GiB em seis ranks, 1,94 tok/s.
Esta fase responde **"serve para quê?"**, e a resposta tem de ser um número de
produto: **itens por hora na rota de triagem**, no mesmo caminho que os outros
motores percorreram (o roteador do LangGraph), para a comparação ser honesta.

Rodado em 30/11/2026. Instrumentos: [`../faseH/fase-o.sh`](../faseH/fase-o.sh)
e [`../faseH/55-rota-teto.yaml`](../faseH/55-rota-teto.yaml).

## O que roda, e por que o arranjo é exclusivo

Seis ranks mais coordenador ocupam os seis nós de trabalho. **Não convive**
com as réplicas do `1.7B`, com o TP do `30B-A3B` nem com o `4B`: a fase começa
derrubando as três rotas. O `n8n` e os cinco LangGraph ficam de pé — ~600 MiB
contra os 9,84 GiB de camadas do `rank5`, contaminação já registrada na Fase H
e que vale manter porque manter **o caminho igual** é o que torna
`itens/hora` comparável com os 72,9 do `4B`.

Itens medidos: as **5 perguntas da rota assíncrona** — a rota que esta fase
existe para responder — mais o **`sin-05`**, que custa ~2 min e testa uma
previsão específica.

## Previsão registrada, antes de medir

Derivada do que a Fase H mediu neste mesmo arranjo: prefill **378 ms/token**
em prompt de 1.818 tokens, geração longa **1,61 tok/s**.

O anexo tem 2.256 bytes. Em tokens Qwen são ~680 (bate com os ~650/página da
Fase R-1); **o tokenizador do `gpt-oss` rende ~2× o do Qwen** no mesmo texto
(98 contra 45–52, medido na Fase H), então o item de uma página chega ao motor
com **~1.200 a 1.500 tokens**.

| | previsão |
| :--- | ---: |
| prefill de um item de uma página | 1.200–1.500 tok × 378 ms = **7 min 34 s a 9 min 27 s** |
| geração (3–4 linhas, ~80–150 tok a 1,61 tok/s) | 50 a 93 s |
| **relógio por item de uma página** | **8 a 11 min** |
| **itens/hora na rota assíncrona** | **5,5 a 7,5** |
| bateria inteira (5 assíncronas + `sin-05` + aquecimento) | 45 a 60 min |

> **Isto corrige para baixo o número que o PLANO trazia.** Lá a Fase O
> estimava 5 min 39 s por item e 10,6 itens/hora, contando o prefill sobre o
> tamanho do prompt em tokens **Qwen**. O tokenizador do `gpt-oss` dobra a
> conta, e a Fase H já tinha medido isso — o PLANO não aplicou. O erro é de
> estimativa, não de medição.

**Qualidade.** Ele **fecha o `pag-02`** (a ironia), que nem o `1.7B` nem o
`30B` nem o `4B` fecharam, e acerta 5 ou 6 de 6. Se ele **não** fechar, a
conclusão é mais dura e mais interessante: **ironia não é problema de
tamanho.**

**E o que ele não resolve: `sin-05`.** Previsão explícita — ele também inventa
a política de devolução da loja, porque isso não é tamanho, é ausência de RAG.
Se ele inventar, a Fase R (RAG) deixa de ser "mais um cenário" e passa a ser
**a única resposta** para essa classe de falha, em qualquer tamanho de modelo.

**E a decisão de produto, prevista: ele perde mesmo ganhando.** A 6 itens/hora
e com a concorrência desta aula sendo **1** (cada aluno tem o próprio
ambiente), um aluno drena 6 e-mails por hora de aula. Ele é motor de **fila
noturna de baixo volume e alto valor** — jurídico, compliance —, não de aula
nem de balcão.

## Resultados

_(a preencher quando a bateria terminar)_
