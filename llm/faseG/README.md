# Fase G — réplicas do modelo pequeno, uma por nó

"Comparar com vários nós" tem dois sentidos, e o plano só havia medido um.

**Sentido 1, repartir um modelo** (Fases C e E): `--rpc` com os tensores
fatiados entre os nós. Resultado: +5 a 9% no `Qwen3-8B`, **−26 a −29%** no
`gemma-4-12B`, prefill sempre pior. Distribuir só se justifica quando o modelo
não cabe.

**Sentido 2, replicar o modelo** (esta fase): quatro cópias do `Qwen3-1,7B`,
uma por nó, atrás do mesmo Service. É o sentido que uma aula precisa, e é o
oposto do primeiro — aqui não há nada a sincronizar.

## Resultado: 23,48 tok/s agregados, com velocidade cheia por aluno

Vazão = tokens entregues ÷ relógio até a última requisição terminar.

| simultâneas | **vazão agregada** | por requisição | pior TTFT |
| ---: | ---: | ---: | ---: |
| 1 | 6,68 tok/s | 8,07 | 1,5 s |
| 2 | 12,54 | 8,05 | 1,7 s |
| **4** | **23,48** | 7,6 a 9,8 | **1,9 s** |
| 8 | 19,89 | 2,6 a 9,8 | 4,9 s |

A previsão registrada em `50-replicas.yaml` antes de medir — "agregado ~22 a
25, ~7,5 por requisição, pior TTFT ~2 s" — acertou as três colunas.

Até quatro, o escalonamento é quase linear: cada requisição cai num nó
diferente e ninguém divide nada. **Em oito a vazão cai** para 19,89 e a
velocidade individual vai a 2,6–5,1 tok/s: duas requisições por nó, o mesmo
teto de 2 vCPU da Fase F mais o custo de trocar de contexto.

## Contra as outras topologias, com quatro simultâneas

| configuração | agregado | por aluno | pior TTFT | 300 tokens em |
| :--- | ---: | ---: | ---: | ---: |
| **4 réplicas `Qwen3-1,7B`** | **23,48** | **7,6–9,8** | **1,9 s** | **41 s** |
| 1 nó `Qwen3-1,7B`, 4 slots | 9,03 | 3,26 | 6,4 s | 1 min 38 s |
| `Qwen3-30B-A3B` TP, 4 nós | 3,75 | 5,52 | 58,9 s | 1 min 53 s |
| `Qwen3-30B-A3B` PP, 4 nós | 3,41 | 1,32 | 25,2 s | 4 min 14 s |

**6,9× a vazão do melhor 30B distribuído**, e com quatro alunos a espera é a
mesma de um aluno sozinho.

## O que isso não resolve

**Qualidade.** `Qwen3-1,7B` não é `Qwen3-30B-A3B`, e esta fase não mede acerto
— mede relógio. A decisão final do assistente depende de uma medida de
qualidade que o plano ainda não tem.

**Prompt longo.** Réplicas não mudam o prefill: continua ~36 ms/token, ou seja
1 min 14 s para 2.000 tokens de entrada, por aluno.

**Além de oito.** Não medido. A curva já virou entre 4 e 8, então o limite
desta infraestrutura para uma turma de trinta é pergunta aberta — e a resposta
provável é mais nós, não mais slots.

## Rodar

```sh
kubectl apply -f 50-replicas.yaml
kubectl -n llm rollout status deploy/motor-fase-g --timeout=1800s
sh ../concorrencia.sh
NIVEIS='8' sh ../concorrencia.sh
```

Cada nó baixa o 1,03 GiB para o seu próprio `/models` (o volume de rascunho de
10 GB), com initContainer idempotente. O `podAntiAffinity` garante uma réplica
por nó — sem ele, duas réplicas no mesmo nó dividiriam os mesmos 2 vCPU e a
medição perderia o sentido.
