# Inferência distribuída de LLM em CPU, no AWS Academy

Somar a RAM de várias máquinas pequenas para rodar modelos que não cabem em
nenhuma delas — e medir, com método, se o resultado é usável.

O ambiente é um Learner Lab da AWS Academy: **teto de `.large`, todo tipo
permitido com 2 vCPU, 9 instâncias na conta inteira, nenhuma GPU disponível
hoje**. A infraestrutura está no repositório
[`config`, pasta `genai/`](https://github.com/tonanuvem/config/tree/main/genai);
aqui ficam os manifestos, os scripts de medição e os resultados.

| | |
| :--- | :--- |
| **O plano e o raciocínio completo** | [`DESCRICAO.md`](DESCRICAO.md) — 1.600 linhas, ordem cronológica, com as correções no lugar onde o erro foi publicado |
| **O que vem agora** | [`PLANO.md`](PLANO.md) — fases I a N em **duas rotas de produto**: síncrona (chatbot, pergunta curta) e assíncrona (triagem de comentário ou e-mail de uma página), com 9 indicadores de velocidade e 7 de qualidade, e as previsões registradas antes de medir |
| **Os manifestos das duas rotas** | [`rotas/README.md`](rotas/README.md) — motor por rota, um LangGraph por motor, e os quatro fluxos do n8n |
| **Quem conduz as baterias** | [`n8n/README.md`](n8n/README.md) — o n8n dispara, grava a resposta inteira e é quem implementa a diferença entre esperar e enfileirar |
| **Os limites da conta, validados** | [`AWSACADEMY-RESTRICOES.md`](AWSACADEMY-RESTRICOES.md) |
| **A fila que executa as medições** | [`fila/README.md`](fila/README.md) |
| **Tudo isso sem jargão** | [`EXPLICANDO-SIMPLES.md`](EXPLICANDO-SIMPLES.md) — para explicar a quem tem 10 anos, ou pressa |

## As três respostas, em uma frase cada

1. **Distribuir só compensa quando o modelo não cabe.** Com um modelo que cabe
   em um nó, quatro nós compram de 5 a 9% de geração (`Qwen3-8B`) ou **pioram
   tudo em 26 a 29%** (`gemma-4-12B`).
2. **Para uma sala de aula, a resposta não é distribuir: é replicar.** Quatro
   réplicas de um modelo pequeno dão **23,48 tok/s agregados**, 6,9× o melhor
   30B distribuído, e com quatro usuários a espera é a de um usuário sozinho.
3. **O cluster se justifica por alcance, não por velocidade.** O
   `gpt-oss-120b`, 59,03 GiB, roda a 1,94 tok/s em seis máquinas de 2 vCPU —
   e não roda de jeito nenhum em uma.

## Todo modelo medido, em um lugar

Prompt curto = 45 a 98 tokens, conforme o tokenizador. Prompt longo = 1,8 a 2,0
mil tokens. Tudo com nonce anti-cache, `temperature=0`, raciocínio desligado,
`prompt_tokens` contado pelo motor, uma requisição por vez.

| fase | modelo | tipo | ativos | arquivo | topologia | ger. curto | ger. longo | prefill | TTFT curto |
| :--- | :--- | :--- | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| [F](faseF/README.md) | `Qwen3-1.7B` | denso | 1,7B | 1,03 GiB | 1 nó | **7,58** | 4,14 | 40 ms/tok | **1,8 s** |
| [F](faseF/README.md) | `Qwen3-4B` | denso | 4B | 2,33 GiB | 1 nó | 3,44 | 1,90 | 97 | 4,3 s |
| [B](faseB/README.md) | `Qwen3-30B-A3B` | **MoE** | 3B | 17,0 GiB | TP, 4 nós | **5,79** | **4,93** | 111 | 5,0 s |
| [A](faseA/README.md) | `Qwen3-30B-A3B` | **MoE** | 3B | 17,0 GiB | PP, 4 nós | 4,01 | 2,03 | 162 | 7,6 s |
| [C](faseC/README.md) | `Qwen3-8B` | denso | 8B | 4,68 GiB | 4 nós | 2,00 | 1,44 | 251 | — |
| [C](faseC/README.md) | `Qwen3-8B` | denso | 8B | 4,68 GiB | 1 nó | 1,90 | 1,32 | **183** | — |
| [H](faseH/README.md) | `gpt-oss-120b` | **MoE** | 5,1B | **59,03 GiB** | PP, 6 nós | 1,94 | 1,61 | 378 (longo) | 56 a 94 s |
| [E](faseE/README.md) | `gemma-4-12B` | denso | 12B | 6,50 GiB | 1 nó | 1,26 | 1,08 | 318 | — |
| [E](faseE/README.md) | `gemma-4-12B` | denso | 12B | 6,50 GiB | 4 nós | 0,90 | 0,80 | 400 | — |

**A régua que organiza esta tabela: em CPU, a geração segue os parâmetros
ATIVOS, não o tamanho do arquivo.** O MoE de 30B (17 GiB em disco, 3B ativos) é
mais rápido que o denso de 8B (4,68 GiB). A régua foi usada como previsão
registrada antes de medir em quatro fases e acertou em todas: gemma 1,25
previsto contra 1,26 medido, `Qwen3-4B` −9%, `Qwen3-1.7B` −15%, `gpt-oss-120b`
previsto 1,8 a 2,0 e medido 1,94.

## Com quatro usuários ao mesmo tempo

Vazão = tokens entregues ÷ relógio até a última requisição terminar. **Somar o
`tps` de cada requisição infla o número**, porque ignora o tempo de fila — foi
o erro de método mais caro deste projeto, e todos os valores abaixo saíram
recalculados dos logs originais.

| configuração | **vazão agregada** | por usuário | **pior TTFT** |
| :--- | ---: | ---: | ---: |
| [**4 réplicas `Qwen3-1.7B`**](faseG/README.md) | **23,48 tok/s** | 7,6 a 9,8 | **1,9 s** |
| `Qwen3-1.7B`, 1 nó, 4 slots | 9,03 | 3,26 | 6,4 s |
| `Qwen3-1.7B`, 1 nó, 1 slot | 6,09 | 7,63 | 25,4 s |
| `Qwen3-30B-A3B` TP, 4 nós | 3,75 | 5,52 | 58,9 s |
| [`Qwen3-30B-A3B` PP, 4 nós, 4 slots](faseD/README.md) | 3,41 | 1,32 | 25,2 s |
| `Qwen3-30B-A3B` PP, 4 nós, 1 slot | 2,96 | 4,31 | 65,5 s |

**O que separa as duas engines sob carga não é pipeline contra tensor: é ter
slots contra não ter.** Com `-np 1`, o PP se comporta como o TP. O
`dllama-api` serve por um laço de `accept` serial e não tem o mecanismo.

## A matriz de decisão, fechada

| cenário | escolha | o número que decide |
| :--- | :--- | :--- |
| um usuário, contexto longo (RAG) | **TP** (`distributed-llama`) | 3,9× a geração do PP em 8k (2,75 contra 0,71 tok/s) |
| muitos usuários (aula) | **réplicas de modelo pequeno** | 23,48 tok/s agregados, pior TTFT de 1,9 s |
| modelo que não cabe em um nó | **TP** se couber em 4 | 5,79 contra 4,01 tok/s do PP |
| modelo que não cabe em 4 nós | **PP** (`llama.cpp` RPC) | é a única engine que roda em 5 ou 6 nós |
| modelo que cabe em um nó | **um nó** | distribuir é neutro no melhor caso e −29% no pior |

## Quanto mais lento que o mercado, em segundos

Resposta de 300 tokens, contra um modelo comercial de raciocínio aceitável e
muito usado (~46 a 48 tok/s, TTFT de 10,6 a 17,7 s) — não contra o mais rápido
do mercado, porque o objetivo nunca foi ganhar, e sim ser usável.

| | nosso melhor | o baseline | diferença |
| :--- | ---: | ---: | ---: |
| pergunta curta | 41 s (`Qwen3-1.7B`) | 17 s | **+24 s** |
| documento de 2.000 tokens | 2 min 26 s (`Qwen3-1.7B`) | 18 s | +2 min 9 s |
| documento de 8.000 tokens | 24 min 9 s (30B PP) | 19 s | +23 min 50 s |

**Em pergunta curta o nosso TTFT (1,8 s) é mais rápido que o do modelo
comercial de raciocínio** — a resposta inteira chega em 41 s contra 17 s. Em
prompt longo a diferença vira ordem de grandeza, e o culpado é sempre o
prefill, que nenhuma escolha de paralelismo resolve. A tabela completa, com os
três cenários e o que ela **não** diz, está em
[`DESCRICAO.md`](DESCRICAO.md#tabela-comparativa-quantos-segundos-de-espera-de-verdade).

## As fases

| | o que mediu | estado |
| :--- | :--- | :--- |
| [fase2](fase2/README.md) | n8n + LangGraph sobre o motor, caminho fim a fim | ok |
| [A](faseA/README.md) | `llama.cpp` RPC, 4 ranks (PP) | ok |
| [B](faseB/README.md) | `distributed-llama`, 4 nós (TP) | ok |
| [C](faseC/README.md) | 1 nó contra 4 nós, `Qwen3-8B` | ok |
| [D](faseD/README.md) | concorrência no 30B distribuído | ok, com 2 correções de método |
| [E](faseE/README.md) | `gemma-4-12B` denso, 1 e 4 nós | ok |
| [F](faseF/README.md) | o degrau de baixo: 4B e 1,7B em 1 nó | ok |
| [G](faseG/README.md) | réplicas, uma por nó | ok |
| [H](faseH/README.md) | `gpt-oss-120b` em 6 ranks | ok |
| [I](faseI/README.md) | qualidade nas duas rotas: 10 perguntas fixas, 5 por rota | instrumento pronto e testado, **nada medido** |
| [J a N](PLANO.md) | prefill, roteador + TP × PP, turma de 30, FinOps, caos | **a fazer** |

## Como medir

```sh
sh medir.sh                       # TTFT, tok/s, prefill, uma requisição por vez
sh concorrencia.sh                # 1, 2 e 4 simultâneas; NIVEIS='8' para mais
sh rede.sh                        # banda e latência entre os nós
```

Da Fase I em diante a bateria é conduzida pelo [n8n](n8n/README.md), que grava
**a resposta inteira** de cada modelo a cada pergunta — log de texto não serve
para medir qualidade. Os indicadores saem de
[`faseI/avaliar.py`](faseI/avaliar.py):

```sh
python3 faseI/avaliar.py --resultados /models/n8n/resultados/I
```

E, para rodar uma bateria inteira sem babá, a [fila](fila/README.md):

```sh
setsid nohup sh ~/fila/executar.sh > ~/fila/executor.log 2>&1 < /dev/null &
sh ~/fila/status.sh
python3 ~/fila/consolidar.py      # resultados.csv e resultados.md
```

O executor **morre no stop/start da instância** e precisa ser relançado com a
linha acima — o Learner Lab para as máquinas no fim de cada sessão.

## O método, em quatro regras

Elas vieram de erros publicados neste repositório, não de boas intenções:

1. **Previsão registrada antes de medir**, no comentário do próprio manifesto —
   inclusive quando a previsão é de que vai falhar. Sem isso não há como
   distinguir um acerto de uma racionalização.
2. **Nonce por prompt e aquecimento explícito.** A primeira comparação de
   prefill deste projeto media cache, não prefill.
3. **`prompt_tokens` lido do motor**, nunca estimado — o `gpt-oss` produz 98
   tokens onde o Qwen produz 45.
4. **Vazão é tokens ÷ relógio.** Nunca a soma dos `tps` por requisição.
