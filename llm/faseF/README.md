# Fase F — o degrau de baixo da escada: `Qwen3-4B` e `Qwen3-1,7B` em 1 nó

Esta fase não mexe na hipótese central do plano. Ela responde a pergunta
prática: **existe um modelo nesta infraestrutura que sirva de assistente para
alguém digitando numa aula?**

A Fase C já decidiu *onde* ele roda. Distribuir um modelo que cabe num nó rende
5 a 9% (`Qwen3-8B`) ou **piora** 26 a 29% (`gemma-4-12B`), sempre com prefill
pior. Então a rota `simples` do Model Routing roda em **1 nó**, e o que falta é
achar o tamanho.

O que a Fase C deixou em aberto: `Qwen3-8B` em 1 nó dá **1,90 tok/s**. Isso é
uma palavra a cada meio segundo — legível, mas longe de conversa. Descendo a
escada de parâmetros ativos a velocidade tem que subir, e a questão é quanto.

## Previsão registrada antes de medir

Escalando por parâmetros ativos os 1,90 tok/s medidos do `Qwen3-8B`:

| modelo | ativos | arquivo (Q4_K_M) | previsão |
| :--- | ---: | ---: | ---: |
| `Qwen3-8B` (Fase C) | 8B | 4,68 GiB | — (medido: 1,90 tok/s) |
| `Qwen3-4B` | 4B | 2,33 GiB | **~3,8 tok/s** |
| `Qwen3-1,7B` | 1,7B | 1,03 GiB | **~8,9 tok/s** |

A régua de ativos acertou na casa decimal no `gemma-4-12B` (previu 1,25,
mediu 1,26), mas ali o salto era de 8B para 12B. **Aqui ela extrapola para
baixo por um fator de 4,7, e é onde tem mais chance de falhar:** em modelo
pequeno o custo fixo por token (amostragem, HTTP, tokenizador) deixa de ser
desprezível diante do matmul, então o medido deve ficar *abaixo* da previsão.
Se ficar acima, a régua subestima algo e precisa de revisão.

Os dois em **Q4_K_M**, o mesmo quant da Fase C, de propósito: a régua prevê por
ativos, e trocar o quant troca os bytes por peso — em CPU é a banda de memória
que manda. O repositório oficial `Qwen/Qwen3-1.7B-GGUF` só publica Q8_0 (1,8 GB
em vez de 1,03 GiB), por isso o 1,7B vem do `unsloth`.

## Resultados

| modelo | previsto | **medido, curto** | erro | prefill | TTFT | **~2.000 tok** |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-8B` (Fase C) | — | 1,90 tok/s | — | 183 ms/tok | 8,4 s | 1,32 tok/s |
| `Qwen3-4B` | ~3,8 | **3,44 tok/s** | −9% | 97 ms/tok | 4,3 s | 1,90 tok/s |
| `Qwen3-1,7B` | ~8,9 | **7,58 tok/s** | −15% | 40 ms/tok | **1,8 s** | 4,14 tok/s |

A régua errou para baixo nas duas, como estava previsto acima, e o prefill
seguiu parâmetros quase exatamente (fatores 1,89 e 2,4 para 2× e 2,35× menos
parâmetros). O palpite do README original — "os 183 ms/token do 8B devem cair
para ~90 e ~40" — saiu 97 e 40.

**O 1,7B é a primeira configuração deste projeto que se parece com um
assistente:** primeiro token em 1,8 s e 7,58 tok/s. Uma resposta de 300 tokens
sai em 41 s, contra ~17 s de um modelo comercial de raciocínio. Ver a tabela
de espera em relógio no `DESCRICAO.md`.

## Concorrência: quatro alunos ao mesmo tempo

Vazão = tokens entregues ÷ relógio até a última requisição terminar. Somar os
`tps` por requisição, como fiz na primeira leitura, infla o número: aquele
`tps` exclui o tempo de fila.

| simultâneas | 4 slots | 1 slot (`-np 1`) | pior TTFT, 4 slots | pior TTFT, 1 slot |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 6,26 | 5,79 | 1,5 s | 1,7 s |
| 2 | 6,74 | 6,44 | 3,5 s | 12,0 s |
| 4 | **9,03** | 6,09 | **6,4 s** | 25,4 s |

Os slots compram **+48% de vazão e fila justa**: com um slot só, as quatro
requisições rodam à velocidade cheia uma após a outra (7,5–7,8 tok/s cada) e a
última começa em 25,5 s; com quatro slots, cada uma cai para ~3,3 tok/s e
todas começam em ~6 s.

Em PP distribuído o mesmo controle (`66`) deu só **+14%** (2,96 → 3,41): lote
em um nó amortiza banda de memória, lote atravessando RPC paga ida e volta por
token. Ver a tabela única no `DESCRICAO.md`, que recalcula todas as corridas
com a mesma métrica.

Quatro alunos simultâneos: ~3,3 tok/s cada, 300 tokens em 1 min 37 s, primeira
palavra em ~6 s. Além de quatro, enfileira — não medido.

## O que falta

O que a tabela acima não diz, e decide a escolha: **qualidade.** Velocidade
está resolvida; o que falta é medir o que cada degrau acerta. Isso não é
medição de infraestrutura e ainda não está no plano.

## O que isso decide

Se o 4B der ~3,8 tok/s, a rota do assistente fica com ele: **duas vezes a
velocidade do 8B pela metade do arquivo**, e qualidade ainda defensável para
tarefas de aula. Se só o 1,7B chegar a algo conversacional, a decisão passa a
ser sobre qualidade, não sobre infraestrutura — e aí vale medir o que o modelo
acerta, não quão rápido erra.

O prefill é a outra metade, e nela não se deve esperar milagre: ele é
aritmética bruta sobre o prompt inteiro, e o fator entre modelos é o mesmo da
geração. Os 183 ms/token do 8B devem cair para ~90 e ~40, o que ainda deixa um
prompt de 2.000 tokens em minutos, não em segundos. **Para assistente de aula,
prompt curto é parte do projeto, não detalhe de uso.**

## Rodar

```sh
sh aplicar.sh        # baixa os dois e mede os dois
sh aplicar.sh 4b     # só o Qwen3-4B
sh aplicar.sh 17b    # só o Qwen3-1,7B
```

Pela fila (é como foi rodado de verdade), as tarefas estão em
`config/genai/fila/tarefas.txt` com os ids `60-pequenos-download`,
`61-qwen3-4b-1no` e `62-qwen3-17b-1no`.
