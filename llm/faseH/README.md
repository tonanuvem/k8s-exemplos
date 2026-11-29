# Fase H — `gpt-oss-120b` MXFP4: o modelo que não cabe em quatro nós

59,03 GiB (63.387.346.208 bytes, arquivo único, conferido na API do
HuggingFace). É a última fase do plano e a única que exigiu infraestrutura
nova.

## Por que só o `llama.cpp` RPC roda isso

O `distributed-llama` exige **2^n** nós. Com 59,03 GiB e ~13 GiB úteis por
`r5.large`, são 5 nós no mínimo; o próximo 2^n é **8**, e 8 estouraria o teto
de 9 instâncias da conta (a VM do code-server já ocupa 1).

O `llama.cpp` aceita qualquer número de ranks. Então o maior modelo do plano
roda em **uma engine só** — e isso já é resultado: no topo da escala a escolha
de engine deixa de ser preferência e passa a ser **requisito**.

## Seis ranks, não cinco

59,03 ÷ 5 = **11,8 GiB por rank**, contra ~14 GiB realmente disponíveis num
`r5.large`. Passaria raspando, e um OOM no meio de um prefill de minutos não é
risco que valha correr. Com 6 ranks são **9,84 GiB** cada, com folga.

| componente | nó | observação |
| :--- | :--- | :--- |
| `rank1`–`rank4` | `node1`–`node4` | idênticos aos das Fases A, C, D e E |
| `rank5` | `node5` | nó de aplicação; n8n + LangGraph somam ~500 MiB |
| `rank6` | `node6` | o nó novo |
| coordenador | `node6` | tem de estar onde está o arquivo |

**O `node6` fica com duas coisas e 2 vCPU.** Com `-ngl 99` o coordenador não
calcula camada nenhuma — tokeniza, amostra e orquestra — mas lê o arquivo do
disco e empurra os tensores na subida. A assimetria existe e fica registrada:
**esta fase não é comparável token a token com as Fases A a G**, que tinham um
pod por nó. Ela responde "roda?" e "a que custo?", não "quanto mais rápido".

## Previsão registrada antes de medir

Âncora: `Qwen3-30B-A3B` (3B ativos) em PP com 4 ranks deu **4,01 tok/s** em
prompt curto. O `gpt-oss-120b` tem **~5,1B ativos**. Pela régua de ativos, que
errou de 9 a 15% nas últimas três previsões: 4,01 × 3 ÷ 5,1 = **2,36 tok/s**.

Mas são 6 ranks em vez de 4, e em pipeline cada token atravessa **todos** —
dois saltos a mais por token. Descontando 15 a 25%:

| | previsão |
| :--- | ---: |
| geração, prompt curto | **1,8 a 2,0 tok/s** |
| prefill | 250 a 350 ms/token |
| TTFT, prompt curto | 15 a 20 s |

Se a geração vier muito abaixo de 1,8, a primeira suspeita é **troca de
página**: 59 GiB de arquivo contra EBS gp3, lidos na subida.

## Resultados

A medir.

## Rodar

```sh
kubectl apply -f 45-modelo.yaml      # 59 GiB no node6, retomável
kubectl -n llm wait --for=condition=complete job/baixar-modelo-gptoss --timeout=3600s
kubectl apply -f ../faseA/40-ranks.yaml
kubectl apply -f 40-ranks-extra.yaml
kubectl apply -f 50-gptoss.yaml
kubectl -n llm rollout status deploy/motor-fase-h --timeout=2400s
N=2 sh ../medir.sh
```

`-c 8192` e não 16384, de propósito: com 59 GiB espalhados por seis nós, o KV
de 16k disputaria RAM com as camadas no nó que também hospeda o coordenador.
8k cobre qualquer prompt de aula, e esta fase não é sobre contexto longo — a
Fase B já mostrou que 8k custa de 17 a 24 min de prefill num modelo três vezes
menor.
