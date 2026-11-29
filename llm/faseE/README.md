# Fase E — `gemma-4-12B` denso, em 1 nó e em 4 nós

Esta fase fecha dois argumentos que até aqui tinham um lado só medido.

**Argumento 1: "MoE muda tudo em CPU".** O `Qwen3-30B-A3B` (MoE, 3B ativos,
17,0 GiB) só roda distribuído, então não havia como separar o efeito do MoE do
efeito de distribuir. O `gemma-4-12B` QAT q4_0 tem 6,50 GiB: **cabe em um
`r5.large` e distribui em 4**, igual ao `Qwen3-8B` da Fase C.

**Argumento 2: a régua de parâmetros ativos.** Previsão registrada **antes** de
medir, escalando os 1,90 tok/s do `Qwen3-8B` em 1 nó por parâmetros ativos
(8B → 12B): **~1,25 tok/s**.

## Medido: 1,26 tok/s

| execução | 1 | 2 | 3 |
| :--- | ---: | ---: | ---: |
| geração, prompt curto (49 tok) | 1,26 | 1,26 | 1,25 |

**A régua acertou na casa decimal.** Isso a promove de heurística a instrumento
de planejamento: dá para estimar o custo de um modelo antes de baixar 60 GB — e
foi assim que as Fases F e H foram priorizadas.

## O MoE, com três pontos de medição

Prompt longo (~1,8 a 2,0 mil tokens; o tokenizador do gemma produz menos tokens
para o mesmo texto), mesma janela de 16k:

| modelo | tipo | ativos | arquivo | topologia | geração |
| :--- | :--- | ---: | ---: | :--- | ---: |
| `Qwen3-30B-A3B` | **MoE** | 3B | 17,0 GiB | 4 nós | **2,03 tok/s** |
| `Qwen3-8B` | denso | 8B | 4,68 GiB | 4 nós | 1,44 |
| `Qwen3-8B` | denso | 8B | 4,68 GiB | 1 nó | 1,32 |
| `gemma-4-12B` | denso | 12B | 6,50 GiB | 1 nó | 1,08 |

O MoE de 30B é **1,4× mais rápido que o denso de 8B e 1,9× que o de 12B**,
ocupando 2,6 a 3,6× mais disco. "MoE muda tudo em CPU" deixou de ser
aritmética de parâmetros e passou a ser medição.

## E distribuir o gemma é PIOR que não distribuir

| `gemma-4-12B` | 1 nó | 4 nós | |
| :--- | ---: | ---: | :--- |
| geração, prompt curto (49 tok) | **1,26 tok/s** | 0,90 | **−29%** |
| geração, 1.774 tokens | **1,08** | 0,80 | **−26%** |
| prefill, prompt curto | **318 ms/token** | 400 | 4 nós pior |
| prefill, 1.774 tokens | **311 ms/token** | 413 | 4 nós pior |
| TTFT, 1.774 tokens | **9 min 11 s** | 12 min 12 s | 4 nós pior |

**Nenhuma das cinco medidas melhora ao distribuir.** Na Fase C o `Qwen3-8B` em
4 nós ainda ganhava 5 a 9% na geração e só perdia no prefill; aqui perde nos
dois, em prompt curto e em prompt longo.

Então a conclusão da Fase C não só se mantém, **endurece**: distribuir um
modelo que cabe não é neutro, é negativo, e o quanto depende do modelo. A
razão é a mesma nos dois casos — em PP cada token atravessa a rede entre os
ranks em sequência, e para um modelo denso de 12B esse custo é maior que o
ganho de ter mais núcleos somados.

## O que esta fase decide

- **A rota "qualidade" do Model Routing não é um denso de 12B.** 1,08 tok/s em
  prompt longo significa 4 min 14 s para 300 tokens de resposta; o
  `Qwen3-30B-A3B` MoE entrega quase o dobro da velocidade com o mesmo hardware.
- **Multimodal fica fora.** O repositório do gemma tem um `mmproj`, que não foi
  baixado: o `llama-server` roda o modelo em modo texto sem ele, e visão não
  está no escopo de nenhuma medição do plano.

## Rodar

```sh
kubectl apply -f 50-gemma.yaml
kubectl -n llm wait --for=condition=complete job/baixar-modelo-gemma --timeout=1800s
kubectl -n llm rollout status deploy/motor-fase-e --timeout=1800s
sh ../medir.sh
```
