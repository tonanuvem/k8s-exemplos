# Fase D — concorrência no modelo distribuído, e o erro de método que ela expôs

Quatro requisições ao mesmo tempo, no `Qwen3-30B-A3B` em 4 nós. A pergunta era
se o `continuous batching` do `llama-server` aproveita a CPU que o pipeline
deixa ociosa — em PP cada rank fica em ~0,4 núcleo de 2 disponíveis.

Esta é a fase com **duas correções publicadas**, e as duas valem mais que o
resultado.

## Correção 1: "sem `-np`" não é um slot

A bateria original comparou `-np 4` contra *não passar `-np`* acreditando
comparar quatro slots contra um. O build b12818 do `llama-server` sobe com
**quatro slots sem `-np` nenhum**:

```
sem -np :  n_slots = 4, n_ctx_slot = 16384, kv_unified = 'true'
com -np 4:  n_slots = 4, n_ctx_slot =  4096, kv_unified = 'false'
```

Então aquilo não era um controle: era a mesma configuração duas vezes, e a
conclusão publicada — "`-np 4` ficou igual a `-np 1`" — media a diferença
entre **KV unificado e KV fatiado**, não entre ter e não ter slots. O controle
de verdade é o [`55-um-slot.yaml`](55-um-slot.yaml), com `-np 1` explícito.

Fica o aviso para qualquer medição futura: **`-c` no `llama.cpp` é o KV
TOTAL**, dividido entre os slots. Com `-c 16384 -np 4` cada slot tem 4.096
tokens, não 16.384.

## Correção 2: somar o `tps` de cada requisição infla a vazão

A primeira leitura somava o `tps` que cada requisição reportou. Isso ignora o
tempo que as requisições passaram na fila e conta como simultâneo o que foi
sequencial. A métrica honesta é **tokens entregues ÷ relógio** até a última
terminar. Todos os números abaixo foram recalculados dos logs originais.

## Resultado

| configuração | slots | **vazão agregada** | por requisição | **pior TTFT** |
| :--- | ---: | ---: | ---: | ---: |
| PP, 4 nós, KV fatiado (`-np 4`) | 4 | 3,36 tok/s | 1,17 | **23,8 s** |
| PP, 4 nós, KV unificado (default) | 4 | **3,41** | 1,32 | 25,2 s |
| PP, 4 nós, controle real | **1** | 2,96 | 4,31 | 65,5 s |
| TP (`dllama-api`), para comparar | — | **3,75** | 5,52 | 58,9 s |

**Os slots compram pouca vazão e muita justiça.** +14% de vazão (2,96 → 3,41),
contra o "2 a 3×" que a previsão registrada esperava do continuous batching. Mas
o pior TTFT cai de 65,5 s para 23,8 s: é a diferença entre "todos esperam um
pouco" e "o último espera mais de um minuto".

A previsão registrada no `55-um-slot.yaml` — "o agregado de um slot deve ficar
perto do de quatro, porque cada token atravessa RPC para quatro ranks e a ida e
volta não é amortizada pelo lote" — acertou a direção e errou a magnitude: 2,96
contra 3,41 não é "perto", são 14%.

## O achado que não é correção

**Com `-np 1`, o PP se comporta exatamente como o TP**: velocidade cheia por
requisição (4,31 contra 5,52), fila FIFO, pior TTFT de 65,5 s contra 58,9 s.

Ou seja: a diferença de comportamento entre as duas engines sob carga **não é
pipeline contra tensor — é ter slots contra não ter**. O `dllama-api` serve
por um laço de `accept` estritamente serial e não tem o mecanismo; o
`llama-server` tem, e vem ligado. Isso reescreve a *razão* da recomendação e
mantém a recomendação.

## O que esta fase não resolve

Nenhuma configuração de 30B distribuído passa de **3,75 tok/s agregados**. Para
sala de aula a resposta não está aqui: está na [Fase G](../faseG/README.md),
com réplicas de um modelo pequeno, a 23,48 tok/s.

## Rodar

```sh
kubectl apply -f 50-pp-paralelo.yaml       # 4 slots, KV fatiado
sh ../concorrencia.sh

kubectl apply -f 55-um-slot.yaml           # o controle de 1 slot
sh ../concorrencia.sh
```

O nome do log da medição de um slot ficou `63-concorrencia-17b-1slot`, herdado
da Fase F. Está errado e fica: renomear log de medição apaga rastro.
