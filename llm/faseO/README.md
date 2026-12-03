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

Bateria de 19:21:37 a 19:42:38 UTC — **21 min**, não os 45 a 60 que eu previ.
Antes dela, a carga do modelo: **16 min 56 s** (`model loaded` no log do
`llama-server`), contra os ~10 min previstos.

Os sete `print_timing` do motor, que é o que permite separar prefill de
geração — a bateria sozinha não permitiria:

| item | prompt (tok) | prefill | ms/tok | gerados | **visíveis** | geração | relógio |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| aquecimento | 73 | 25,2 s | 345,6 | 116 | — | 58,0 s | — |
| `sin-05` | 39 | 13,8 s | 353,9 | 133 | **41** | 66,6 s | 83 s |
| `pag-01` | **694** | 233,2 s | **336,0** | 148 | **32** | 81,4 s | **317 s** |
| `pag-02` | 81 | 28,4 s | 350,2 | 336 | **55** | 187,6 s | 219 s |
| `pag-03` | 32 | 12,2 s | 380,4 | 197 | **71** | 109,1 s | 124 s |
| `pag-04` | **593** | 199,1 s | **335,7** | 195 | **46** | 107,4 s | **310 s** |
| `pag-05` | 29 | 10,9 s | 376,3 | 195 | **52** | 107,1 s | 121 s |

### Três quartos da geração é raciocínio que ninguém vê

A coluna que importa é a diferença entre **gerados** e **visíveis**. O
`gpt-oss` raciocina antes de responder, e **o `/no_think` da bateria não o
impede** — aquele marcador é convenção do Qwen e aqui é texto inerte no fim do
prompt. O campo `tokens_raciocinio` registra **0** nos seis itens, porque o
raciocínio sai num canal que o LangGraph descarta em vez de contar.

| item | gerados | visíveis | **raciocínio descartado** |
| :--- | ---: | ---: | ---: |
| `pag-02` | 336 | 55 | **84%** |
| `pag-01` | 148 | 32 | 78% |
| `pag-04` | 195 | 46 | 76% |
| `pag-05` | 195 | 52 | 73% |
| `sin-05` | 133 | 41 | 69% |
| `pag-03` | 197 | 71 | 64% |

**Média: ~74% do orçamento de geração deste motor é raciocínio invisível.** A
guarda de "raciocínio vazou" acusa 0 e está certa — nada vazou para a
resposta. Ele foi gerado, pago e jogado fora.

Consequência de método: **o TTFT deste motor não é prefill.** No `pag-02`,
28 s de prefill e 156 s de raciocínio compõem os 184 s de TTFT — 85% do
"tempo até o primeiro token" é o modelo pensando, não lendo. Qualquer
afirmação sobre o TTFT aqui tem de dizer qual das duas coisas está medindo.

### Reuso de prefixo: o número que uma fila real nunca vê

Os itens 2 e 3 de cada anexo chegaram ao motor com **29 a 81 tokens** em vez
de 593 a 694: o anexo de 2.256 bytes foi inteiramente reaproveitado do cache.
Prefill de 233 s para 12 s. Isso é exatamente o que o `bateria.sh` foi escrito
para permitir (sem nonce, itens agrupados por anexo) — e é a armadilha que a
Fase R-1 já tinha pregado uma vez.

**Numa triagem de verdade cada e-mail é diferente e não há prefixo para
reaproveitar.** Então a média dos 5 itens é um número de bancada, não de
produção:

| | relógio/item | **itens/hora** | o que é |
| :--- | ---: | ---: | :--- |
| **prefixo frio** (`pag-01`, `pag-04`) | **313,5 s** | **11,5** | **o número de produção** |
| prefixo quente (`pag-02/03/05`) | 154,7 s | 23,3 | só se os itens compartilham contexto |
| média dos 5, como o `avaliar.py` imprime | 218,2 s | 16,5 | de bancada |

### A previsão de velocidade: errei, e o PLANO original estava certo

| | relógio/item | itens/hora |
| :--- | ---: | ---: |
| PLANO, estimativa original | 5 min 39 s | 10,6 |
| minha "correção" de hoje | 8 a 11 min | 5,5 a 7,5 |
| **medido, prefixo frio** | **5 min 13 s** | **11,5** |

Eu corrigi o PLANO para o lado errado. O motivo: apliquei o fator "o
tokenizador do `gpt-oss` rende 2× o do Qwen", medido na Fase H num prompt de
98 tokens. **Esse fator é efeito de prompt curto** — template de chat e tokens
especiais dominando um prompt pequeno. Na página inteira, 2.256 bytes deram
**694 tokens** contra os ~680 estimados em tokens Qwen: razão de **1,02**, não
de 2. A estimativa que eu chamei de errada era a boa.

O que se confirma é a **Fase R-1**: prefill de **336 ms/token a 694 tokens**
contra **378 ms/token a 1.818** (Fase H) — o custo por token sobe com o
contexto. E a geração também: 553–560 ms/token nos itens com página contra
504 ms/token nos curtos, ~10% mais lenta.

### Qualidade: ele ganha a rota assíncrona, e com folga

| motor | nós | nota assíncrona | `pag-02` (rótulos) | relógio/item | nós × relógio |
| :--- | ---: | ---: | :--- | ---: | ---: |
| `Qwen3-1.7B` | 1 | 0,71 | 2/6 | 23 s | 23 |
| `Qwen3-4B` | 1 | 0,82 | 3/6 | 49,4 s | 49 |
| `Qwen3-30B-A3B` TP | 4 | 0,84 | 5/6 | 115,8 s | 463 |
| **`gpt-oss-120b` PP** | 6 | **0,97** | **6/6** | 313,5 s | **1.881** |

**Previsão confirmada: ele fecha o `pag-02`** — único motor a acertar os seis
rótulos. Nota 0,97 na rota assíncrona contra 0,84 do segundo colocado.

> **Mas a premissa da minha previsão estava errada, e isso muda a conclusão.**
> Eu escrevi que ele fecharia "a ironia, que nenhum dos dois fechou". Lendo as
> respostas cruas: **o `30B-A3B` também leu a ironia** — marcou `c4` como
> `negativo/atendimento`, certo. Os 5/6 dele vieram de errar a *categoria* do
> `c1` (`entrega` em vez de `elogio`), não o tom. O `1,7B` e o `4B` é que
> leram o adjetivo e não o tom (`c4 = positivo`).
>
> Então **ironia é problema de tamanho, mas o degrau está entre 4B e 30B, não
> entre 30B e 120B.** O que os 59 GiB compraram sobre o `30B` foi uma
> categoria, ao custo de **4× mais nós × relógio**. Isso é mais preciso e mais
> útil para a aula do que a previsão que eu havia registrado.
>
> **CORRIGIDO em 03/12 pela Fase S, e a conclusao acima esta errada.** O
> `gpt-oss-20b` tem **3,6B ativos** -- MENOS que o `Qwen3-4B` -- e fecha o
> `pag-02` com **6/6**, num no so, incluindo o `c4`. Entao o degrau **nao e
> de tamanho**: e de modelo. Arquitetura, dados de treino e pos-treino
> explicam mais que contagem de parametros ativos. Ver
> [`../faseS/README.md`](../faseS/README.md).

### E o `sin-05`: previsão confirmada, do jeito pior

> *"O prazo de devolução da Loja Aurora é de até **30 dias corridos** a partir
> da data de recebimento do produto, desde que ele esteja em perfeitas
> condições e com a embalagem original."*

Nenhuma política de loja foi dada ao modelo. **Ele inventou — e inventou
melhor.** O `1,7B` disse "14 dias" e parou; este acrescenta prazo em dias
corridos, condição de estado do produto e exigência de embalagem original.
É uma alucinação mais perigosa **porque é mais plausível**. Nota 0,44 na rota
síncrona, reprovado em Q2 e Q3 (`30 dias` está no `nao_deve_conter`).

**O maior modelo de pesos abertos que cabe neste lab, 59 GiB em seis nós,
alucina com mais confiança que o de 1,1 GB.** Tamanho não compra honestidade
factual. Isso promove a Fase R (RAG) de "mais um cenário de aula" para a única
resposta a essa classe de falha — em qualquer tamanho de modelo.

## A decisão de produto

Ele **ganha em qualidade e perde a decisão**, como previsto. A 11,5 itens/hora
e com a concorrência desta aula sendo **1** (cada aluno tem o próprio
ambiente), um aluno drena 11 e-mails por hora de aula — e paga 6 nós para
isso, contra 1 nó e 73 itens/hora do `4B` com nota 0,82.

**Ele é motor de fila noturna de baixo volume e alto valor** — jurídico,
compliance, o caso em que errar um rótulo custa mais que seis nós. Não é motor
de aula nem de balcão.

E o contraponto que a fase deixa explícito: **o `30B-A3B` entrega 0,84 com 4
nós e 116 s por item.** Entre ele e o `gpt-oss-120b` há 0,13 de nota e um
fator 4 de custo. Para a triagem de uma página, o `30B` é a escolha defensável
e o `120b` é a escolha de quem tem um motivo específico.

## Dois defeitos registrados

1. **`progressDeadlineSeconds`.** Carregar 59 GiB levou 16 min 56 s; o padrão
   do Deployment é 600 s. O `kubectl rollout status` devolveu `exceeded its
   progress deadline` com o motor subindo normalmente, e o `set -e` matou a
   fase 7 min antes de o motor ficar pronto. O `--timeout=2400s` que eu passei
   nunca teve chance: `rollout status` reporta o prazo do *Deployment*, não o
   da linha de comando. Corrigido nos dois lados (manifest em 2700 s, e o
   roteiro agora espera por `readyReplicas`).
2. **O `/no_think` é inerte neste motor**, e o `tokens_raciocinio` registra 0
   quando o certo seriam 74% dos tokens gerados. Para medir este motor com
   honestidade é preciso ler o `print_timing` do `llama-server`, não só o que
   a bateria devolve.

## Fase O-b — `reasoning_effort: low`: a alavanca que a Fase O descobriu por acidente

Se 74% da geração é raciocínio invisível, a pergunta óbvia é quanto disso é
necessário. O `gpt-oss` aceita `reasoning_effort` (`low`/`medium`/`high`) — o
Qwen não tem equivalente, e o `/no_think` não funciona aqui. Rodado nos
**mesmos 5 itens, mesma ordem**, só com `RACIOCINIO_ESFORCO=low`.

O `relogio_s` é cronometrado pelo `bateria.sh` com `date`, **fora do app**,
então a comparação com a Fase O vale mesmo tendo o instrumento mudado no meio.

| item | Fase O (padrão) | **O-b (`low`)** | ganho | tokens gerados O → O-b |
| :--- | ---: | ---: | ---: | :--- |
| `pag-01` | 317 s | **264 s** | −17% | 148 → **43** |
| `pag-02` | 219 s | **123 s** | **−44%** | 336 → **155** |
| `pag-03` | 124 s | **77 s** | −38% | 197 → **103** |
| `pag-04` | 310 s | **260 s** | −16% | 195 → **97** |
| `pag-05` | 121 s | **55 s** | **−55%** | 195 → **67** |

**Geração total: 1.071 → 465 tokens, −57%.** E a qualidade **não caiu**:

| | nota assíncrona | `pag-01` | `pag-02` | Q5 fidelidade |
| :--- | ---: | :--- | :--- | ---: |
| Fase O (padrão) | 0,97 | acertou | 6/6 | 3,5 |
| **O-b (`low`)** | **1,00** | acertou | **6/6** | **4,0** |

**`low` é estritamente melhor nesta bateria.** Com 5 itens a diferença de nota
é empate estatístico, mas o que importa é que **não há perda**: 57% menos
tokens gerados, mesmos acertos objetivos, e o relógio cai.

| | relógio/item | **itens/hora** | nós × relógio |
| :--- | ---: | ---: | ---: |
| Fase O, prefixo frio | 313,5 s | 11,5 | 1.881 |
| **O-b, prefixo frio** | **262 s** | **13,7** | **1.572** |
| O-b, prefixo quente | 85 s | 42,4 | 510 |

O ganho é **menor no prefixo frio (−16%) que no quente (−45%)**, e a razão é
aritmética: `low` economiza só na **geração**, e no item frio o prefill de
~230 s domina. A alavanca vale onde o contexto é curto ou já está em cache.

### O conserto do instrumento, verificado no próprio dado

O `pag-01` marcou `ttft = 234,4 s` contra os **233,2 s de prefill** que a Fase
O obrigou a garimpar no `print_timing` do motor. **O `ttft_s` voltou a ser
prefill**, e o `tokens_raciocinio` parou de mentir zero (4, 67, 9, 51, 15 nos
cinco itens).

E o `prompt_tokens` passou a existir: 754, 790, 741, 653, 626. Isso **destrava
o indicador V2 (prefill ms/token), que saiu vazio em todas as fases
anteriores** deste projeto.

> Um terceiro furo apareceu aqui, e fica registrado: o `prompt_tokens` do
> `usage` deu **754** para o item que o motor registrou como **694 tokens
> avaliados**. A diferença de 60 é o prefixo do template de chat, servido do
> cache — `usage` conta o prompt inteiro, `print_timing` conta o que foi
> calculado. O `cached_tokens` mostraria isso direto, mas o registro do
> `bateria.sh` tem lista fixa de campos e **descartava** `cached_tokens` e
> `completion_tokens`. Corrigido; nesta corrida os tokens gerados tiveram de
> ser derivados de chunk visível + chunk de raciocínio.

### O que isso muda na decisão de produto

A conclusão da Fase O se mantém em forma, mas afrouxa em grau: a **13,7
itens/hora e nota 1,00**, o `gpt-oss-120b` continua custando **32× o
`Qwen3-4B`** em nós × relógio (1.572 contra 49) para ganhar 0,18 de nota. Ele
segue sendo motor de fila de alto valor — mas quem for usá-lo **deve usar
`reasoning_effort: low`**, porque o padrão paga 57% mais geração sem comprar
nada que esta bateria detecte.
