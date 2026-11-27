# Fase 2 — camada de aplicação sobre o cluster

Sobe as três camadas que o plano descreve, todas fixadas no **`node5`**:

| Camada | O que é | Service interno |
| :--- | :--- | :--- |
| Processos | **n8n** 2.50.3 | `n8n:5678` — e `NodePort 30678` para fora |
| Lógica de IA | **LangGraph** (FastAPI) | `langgraph:8000` |
| Inferência | **llama.cpp** `llama-server`, OpenAI-compatible | `motor:8080` |

## Por que tudo no node5

O `node5` é o nó de aplicação do plano, de propósito **fora dos 4 ranks**
(`node1`–`node4`). Orquestrar e coletar métricas carrega o apiserver justamente
durante a medição; num rank isso contaminaria o resultado. É também onde está o
volume de **80 GB** (`/models`), então os pesos e o estado do n8n caem no disco
grande em vez do disco raiz de 40 GB.

## Como subir

No master:

```bash
sh aplicar.sh
```

E o n8n abre em `http://<ip-publico-do-node5>:30678`.

## O motor aqui é provisório — de propósito

Esta fase valida **estrutura**, não desempenho. O motor roda em **1 nó** com o
`Qwen2.5-0.5B` (~400 MB em Q4_K_M), só para a cadeia produzir tokens de
verdade. Os números que ele dá não valem como medição: 0,5B num nó não tem
relação com o que o plano quer medir.

A inferência distribuída da **Fase A** (4 ranks com `rpc-server` em
`node1`–`node4`) substitui o Deployment `motor` mantendo o **mesmo Service**.
Como o `llama-server` já é OpenAI-compatible, nada acima precisa mudar — é a
portabilidade que o plano pede, concentrada no `MOTOR_BASE_URL`.

## O que ficou validado (2026-11-27)

Cadeia completa, com tokens reais:

```
POST langgraph:8000/run  →  motor:8080/v1  →  Qwen2.5-0.5B
{"rota":"simples","ttft_s":0.817,"tps":17.22,"tokens":158}
```

- As 3 camadas sobem no `node5` e se encontram **pelo nome do Service** — o n8n
  alcança `http://langgraph:8000/health` de dentro do pod.
- O grafo do LangGraph exercita estado tipado, roteamento por complexidade
  (o *Model Routing* do plano) e **streaming**, sem o qual não há TTFT.
- `NodePort 30678` responde **HTTP 200 de fora da AWS**.
- `/models` no `node5`: 1,1 GB usados de 79,9 GB — cache do HF (`hf/`) e estado
  do n8n (`n8n/`) ambos no disco grande, como projetado.

## Duas decisões que não são óbvias

**`hostPath` em vez de PVC.** O `local-path-provisioner` grava em
`/opt/local-path-provisioner`, que está no disco **raiz de 40 GB** — um PVC
*não* usaria os 80 GB de `/models`. Como os pods já estão presos ao `node5`
pelo `nodeSelector`, o `hostPath` não perde portabilidade nenhuma na prática.

**O motor é fixado por digest, o LangGraph por tag.** No motor o binário é o
que produz as medições, então a tag móvel `:server` trocaria o que está sendo
medido sem aviso. No pod do LangGraph o que precisa ser reprodutível são as
dependências, e essas estão fixadas no `pip install`.

## Pendências conhecidas

- O `pip install` roda no start do pod (~1–2 min), porque o lab não tem
  registry próprio para uma imagem construída. Se virar incômodo, o caminho é
  um `Dockerfile` publicado em algum registry público.
- O n8n sobe **sem autenticação** e o SG do lab libera `0-65353` para
  `0.0.0.0/0`: a porta `30678` está aberta para a internet enquanto o lab roda.
  Para uso além de teste, ligar `N8N_BASIC_AUTH_ACTIVE` ou fechar o SG.
- Falta o **Prometheus**, que o plano lista junto de n8n e LangGraph no nó de
  aplicação.
