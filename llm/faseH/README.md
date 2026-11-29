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

## Resultados: roda

Download em **7 min 53 s** (~128 MB/s). Com o motor carregado:

| | previsto | **medido** |
| :--- | ---: | ---: |
| geração, prompt curto | 1,8 a 2,0 tok/s | **1,94 tok/s** |
| geração, 1.818 tokens | — | 1,61 tok/s |
| prefill, 1.818 tokens | 250 a 350 ms/tok | 378 ms/tok |
| prefill, prompt curto | 250 a 350 ms/tok | **576 a 959 ms/tok** |
| TTFT, prompt curto (98 tok) | 15 a 20 s | **56 a 94 s** |

```
curto (98 tok)   tps 1.95 / 1.92 / 1.94    ttft 56.47 / 93.95 / 59.25 s
longo (1.818)    tps 1.61                   ttft 688.04 s
```

A previsão de **geração** acertou. A de **TTFT** errou por 3 a 5×, por dois
motivos que valem registro: o prefill por token é pior em prompt curto (vale
em todas as fases, e aqui mais), e o tokenizador do gpt-oss produz **98
tokens** para o mesmo texto que rende 45–52 nos Qwen — metade do erro é prompt
duas vezes maior, não prefill mais lento.

### A variância do prefill não está explicada

576, 611 e 959 ms/token na mesma configuração — 66% de variação — com a
geração cravada em 1,92–1,95. Suspeitas, nenhuma isolada: o `node6` divide 2
vCPU entre coordenador e `rank6`, e o prefill é a fase que mais carrega o
coordenador; e jitter de sincronismo entre seis ranks, o dobro das outras
fases. Isolar exigiria um sétimo nó, fora do teto de 9 instâncias da conta.

### Seis ranks era necessidade, não cautela

| rank | nó | RAM |
| :--- | :--- | ---: |
| `rank1` | `node1` | **11.777 Mi** |
| `rank2`–`rank5` | `node2`–`node5` | ~10.120 Mi |
| `rank6` | `node6` | 8.940 Mi |

Total ~61,9 GiB. O `llama.cpp` deu **1,7 GiB mais ao `rank1`**. Com cinco
ranks a média seria 12,4 GiB contra o limite de 12 GiB — e com esse
desequilíbrio o rank mais carregado estouraria. O OOM que a decisão queria
evitar era real.

Os ranks ficaram em ~300 m de CPU de 2 núcleos. Mesma ociosidade da Fase A:
com 120B de pesos e 12 vCPU somados, o gargalo continua sendo **banda de
memória**, não cálculo.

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
