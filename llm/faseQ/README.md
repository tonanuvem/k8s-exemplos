# Fase Q — `Qwen3-14B`: a régua acima de 5,1B, e o que o 14B denso não compra

Medido em 30/11/2026, 21:08 a 21:23 UTC. Dados crus em `medicoes/2026-11-30/`,
log do encadeamento em `medicoes/2026-11-30/fechar.log`. Instrumentos:
[`../rotas/17-motor-14b.yaml`](../rotas/17-motor-14b.yaml) e
[`../fechar.sh`](../fechar.sh).

## Por que esta fase existe

A régua deste projeto — *a velocidade de geração em CPU segue os parâmetros
**ativos**, não o tamanho do arquivo* — foi ajustada em seis medições, e o
maior ponto dela tinha **5,1B ativos** (`gpt-oss-120b`). Acima disso ela nunca
foi testada: era extrapolação.

O `Qwen3-14B` é **denso** — 14B de arquivo e 14B ativos, **2,7× o maior ponto
da régua** — e roda num nó só, sem topologia distribuída para contaminar.

E a Fase O deu um segundo motivo: o `Qwen3-30B-A3B` (**3B ativos**) tirou 0,84
na rota assíncrona usando **quatro nós**. O 14B tem quase 5× mais ativos e
cabe em **um**.

## Previsão registrada: acertou

| | previsão | **medido** |
| :--- | ---: | ---: |
| geração, itens longos | **1,0 a 1,1 tok/s** | **1,00 / 1,00 / 1,00 / 1,02 / 1,02** |

Os cinco itens de uma página deram `tps` praticamente idêntico. Com `k = tok/s
× ativos`, isso dá **k = 14,0** contra os **13,8** que a régua assumia: erro de
1,4%, a melhor previsão da série.

> **Uma correção ao que eu disse durante a corrida.** Nos primeiros itens
> (`sin-01` a `sin-04`) o `tps` deu 0,56 a 0,99, e eu afirmei no meio da
> medição que *"o k não é constante"* e que a previsão ia falhar. Estava
> errado: aquelas são respostas de **2 a 8 tokens**, onde o `tps` é ruído — o
> mesmo viés que distorceu a média do `1,7B` na Fase T-3. O item síncrono de
> resposta longa (`sin-05`, 57 tokens) já deu **1,11**, e os cinco de uma
> página cravaram 1,00. **A régua era o sinal; a minha dúvida era o ruído.**

### E o prefill confirma a régua por outro caminho

| motor | ativos | prefill |
| :--- | ---: | ---: |
| `Qwen3-4B` | 4B | ~86 ms/tok |
| **`Qwen3-14B`** | **14B** | **316 ms/tok** |

3,7× o prefill para 3,5× os ativos. E o `gpt-oss-120b`, com **5,1B ativos**
mas seis nós em pipeline, deu 336 ms/tok — **praticamente o mesmo prefill que
o 14B num nó só**. É o custo do sincronismo aparecendo em números: 2,7× menos
ativos, distribuídos, não compram prefill melhor.

> **O indicador V2 saiu preenchido pela primeira vez neste projeto:**
> `316,46 ms/tok`. Ele ficou vazio em todas as fases anteriores porque o
> `prompt_tokens` vinha nulo — consertado junto com a captura de raciocínio
> (ver [`../faseO/README.md`](../faseO/README.md)).

## Qualidade: o 14B denso não bate o 30B MoE — e nem o 4B

Médias dos 5 itens, do mesmo jeito para todos (inclui reuso de prefixo em
todos os casos, então a comparação é de igual para igual):

| motor | nós | nota assíncrona | `pag-02` | relógio/item | **nós × relógio** |
| :--- | ---: | ---: | :--- | ---: | ---: |
| `Qwen3-1.7B` | 1 | 0,71 | 2/6 | 23 s | **23** |
| `Qwen3-4B` | 1 | **0,82** | 3/6 | **49,4 s** | **49** |
| **`Qwen3-14B`** | **1** | **0,82** | 4/6 | 149,2 s | **149** |
| `Qwen3-30B-A3B` TP | 4 | 0,84 | 5/6 | 115,8 s | 463 |
| `gpt-oss-120b` PP (`low`) | 6 | **1,00** | 6/6 | 155,8 s | 935 |

Três leituras, em ordem de quanto incomodam:

**1. O 14B é dominado pelo 4B.** Mesma nota (0,82), mesmo número de nós, e
**3× o relógio**. Pela regra desta bateria — *diferença de uma resposta lê-se
como empate* — o único ganho mensurável do 14B foi **um rótulo** do `pag-02`
(4/6 contra 3/6). Subir de 4B para 14B na mesma família, nesta tarefa,
**comprou um rótulo e custou 3× o tempo**.

**2. O MoE ganha a discussão de arquitetura.** O `30B-A3B` tem **3B ativos** —
menos de um quarto dos 14B — e entrega 0,84 contra 0,82, com 5/6 contra 4/6 no
`pag-02`. **Menos parâmetros ativos, mais qualidade.** Para quem decide
arquitetura, isso é o argumento do MoE medido em vez de citado.

**3. Mas a topologia do 30B não se justifica.** Ele gasta **463** de nós ×
relógio contra **149** do 14B, para 0,02 de nota — empate pela régua da
bateria. **O TP de quatro nós custa 3,1× um nó só para entregar o mesmo.** Se
o objetivo é a rota assíncrona com orçamento de nós, o 14B num nó substitui o
30B em quatro; se o objetivo é qualidade máxima, nenhum dos dois chega ao
`gpt-oss-120b`.

### Rota síncrona: fora do SLA

| motor | V1 TTFT | V2 prefill | V3 tok/s | p95 relógio | SLA | nota |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: |
| `Qwen3-14B` | **13,45 s** | 316,46 ms/tok | 0,85 | 66 s | **fora** | 0,84 |

O SLA do chatbot é TTFT ≤ 5 s. **13,45 s é quase 3× o teto**, e isso não é
ajustável: é o prefill de 14B ativos em 2 vCPU. **A rota síncrona continua
sendo do `Qwen3-4B`** (3,88 s, nota 0,89) — que agora tem um segundo motivo
além da velocidade, porque o 14B também não ganha dele em qualidade.

## Um defeito do avaliador, pego por comparar duas respostas cruas

No `sin-01` ("quanto é 15% de 80?") o 14B respondeu **`12.`** e foi
**reprovado**. O `Qwen3-4B` respondeu **`12`** e passou. Mesma resposta,
veredictos opostos — **o ponto final reprovava**.

A borda de `contem()` usava `(?<![\w,.])` e `(?![\w,.])`, para que `12` não
casasse em `120` nem em `12,5`. O `.` na lista também rejeitava pontuação de
frase. A regra correta bloqueia **separador seguido de dígito**:

```
(?<!\w)(?<!\d[,.])  12  (?!\w)(?![,.]\d)

  "12."    casa      (ponto final)      "120"   não casa (dígito continua)
  "12, e"  casa      (vírgula de frase)  "12,5"  não casa (decimal)
```

Reavaliei **as seis baterias** já medidas. O conserto mexeu em **exatamente um
número**: a nota síncrona do 14B, **0,72 → 0,84**. Nenhum outro motor se move,
porque nenhum outro terminou resposta numérica com ponto. **Nenhuma conclusão
anterior deste projeto muda.**

## Para a aula

Esta fase é a que mais rende por minuto rodado: **15 min de bateria** para
responder três perguntas de arquitetura que normalmente se respondem com
opinião — *parâmetro ativo prevê velocidade?* (sim, com 1,4% de erro),
*modelo denso maior é melhor?* (não: o 4B empata com o 14B), *vale distribuir?*
(não nesta faixa: um nó empata com quatro).

E o custo de infraestrutura é o menor de todas: **8,38 GiB baixados em ~60 s a
140 MB/s e carregados em 27 s**, num disco `/models` de 10 GB que os
`node1`–`node3` já têm. Sobraram 1,4 GiB.
