# Fase S — `gpt-oss-20b`: o arquivo maior que roda três vezes mais rápido

Medido em 03/12/2026. Dados em `medicoes/2026-12-03/`, manifesto em
[`../rotas/19-motor-20b.yaml`](../rotas/19-motor-20b.yaml).

## O que esta fase testava

Dois alvos independentes, cada um com previsão registrada antes de medir.

**1. A régua de parâmetros ativos, no caso mais limpo que existe.** O arquivo
do `gpt-oss-20b` tem **11,28 GiB** contra **8,38 GiB** do `Qwen3-14B` — é
**1,35× maior** — e tem **3,6B de parâmetros ativos** contra 14B, **um
quarto**. Se a régua vale, o arquivo maior roda muito mais rápido.

**2. Nota de benchmark transfere entre tarefas?** Na matriz da Elastic este
modelo é **"Poor" em 4 das 8 tarefas** dela, enquanto o `gpt-oss-120b` é
"Excellent" em quase todas.

## Velocidade: a régua acerta a direção e erra a escala

| item | `Qwen3-14B` | **`gpt-oss-20b`** | |
| :--- | ---: | ---: | ---: |
| `pag-01` | 0,98 tok/s · 269 s | **2,80 · 154 s** | 2,9× |
| `pag-02` | 0,98 · 101 s | **2,91 · 67 s** | 3,0× |
| `pag-03` | 1,00 · 55 s | **2,94 · 75 s** | 2,9× |
| `pag-04` | 1,02 · 124 s | **2,82 · 124 s** | 2,8× |
| `pag-05` | 1,02 · 30 s | **2,77 · 30 s** | 2,7× |
| **média** | **1,00 tok/s** | **2,85 tok/s** | **2,9×** |

**O arquivo 1,35× maior gera 2,9× mais rápido.** É a demonstração mais direta
que o projeto produziu de que o que manda é **parâmetro ativo**, não tamanho
de arquivo — e ela cabe num nó e em dez minutos.

### A previsão errou por 11%, e o motivo é útil

> Previsão registrada: **3,2 a 3,9 tok/s**. Medido: **2,85**.

Derivei a faixa de `k` entre 11,6 (âncora do `Qwen3-4B`) e 14,0 (âncora do
`Qwen3-14B`). O medido dá `k = 2,85 × 3,6 = **10,3**`.

Mas o `gpt-oss-120b` tinha dado `k = 1,94 × 5,1 = **9,9**`. **O `k` é da
família, não universal:**

| família | modelo | ativos | tok/s | **k** |
| :--- | :--- | ---: | ---: | ---: |
| Qwen3 | 1.7B | 1,7B | 7,58 | 12,9 |
| Qwen3 | 4B | 4B | 2,89 | 11,6 |
| Qwen3 | 14B | 14B | 1,00 | 14,0 |
| **gpt-oss** | **20b** | **3,6B** | **2,85** | **10,3** |
| **gpt-oss** | **120b** | **5,1B** | **1,94** | **9,9** |

Ancorando no irmão da mesma família, a previsão teria sido `9,9 ÷ 3,6 =
2,75 tok/s` — **erro de 3,6%** em vez de 11%. A regra que sai daqui:
**ancore a régua dentro da família**; entre famílias ela prevê a ordem de
grandeza, não o número.

## Qualidade: ele fecha a ironia, num nó só

| motor | nós | nota assínc | critérios | `pag-02` | itens/hora | **nós × relógio** |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: |
| `Qwen3-1.7B` | 1 | 0,71 | 0,73 | 2/6 | 153,8 | **23** |
| `Qwen3-4B` | 1 | 0,82 | 0,90 | 3/6 | 71,7 | **50** |
| `Qwen3-14B` | 1 | 0,82 | 0,93 | 4/6 | 23,8 | **151** |
| **`gpt-oss-20b`** | **1** | **0,90** | **0,95** | **6/6** | **40,0** | **90** |
| `Qwen3-30B-A3B` TP | 4 | 0,84 | 0,97 | 5/6 | 31,1 | 463 |
| `gpt-oss-120b` PP | 6 | 1,00 | 1,00 | 6/6 | 23,1 | 935 |

**Q1 = 1 na rota assíncrona: ele acertou TODOS os mecanismos objetivos**,
incluindo os seis rótulos do `pag-02` — o `c4` marcado como
`negativo/atendimento`, que é o discriminador de ironia (elogio literal,
reclamação real). Antes dele, só o `30B-A3B` em quatro nós e o
`gpt-oss-120b` em seis haviam lido o tom em vez do adjetivo.

> **Isto reabre a Fase Q.** Lá eu concluí que *"ironia é problema de tamanho,
> e o degrau está entre 4B e 30B"*. Está errado: o `gpt-oss-20b` tem **3,6B
> ativos** — menos que o `Qwen3-4B` — e fecha a ironia que o `14B` erra. O
> degrau não é de **tamanho**, é de **modelo**. Arquitetura, dados de treino
> e pós-treino explicam mais que a contagem de parâmetros.

## A previsão sobre benchmark: confirmada

> Previsão registrada: na nossa bateria ele fica **acima de 0,80**, contra o
> "Poor em 4 das 8 tarefas" da Elastic.

Medido: **0,90**, segundo melhor de seis motores, atrás apenas do
`gpt-oss-120b` com seis nós.

**Nota de benchmark não transfere entre tarefas.** As tarefas da Elastic são
gerar ES|QL e responder sobre APM, com juiz LLM; a nossa é triagem de
comentário, com gabarito. O mesmo modelo é "Poor" lá e quase o melhor aqui.
Quem escolhe modelo por tabela de terceiro está escolhendo pela tarefa de
outra pessoa.

## O custo

A 90 de nós × relógio, ele custa **1,8× o `Qwen3-4B`** e entrega 0,90 contra
0,82 — e custa **1/5 do `30B-A3B`** entregando mais nota. Na rota assíncrona
deste lab, **é a melhor relação que existe**: só o `gpt-oss-120b` o supera,
a **10× o custo**.

E ele roda com `reasoning_effort: low` por padrão, decidido pela Fase O-b.
O V9 mostra **33,76%** da geração ainda indo em raciocínio invisível.

## Dois defeitos registrados

**1. A URL do manifesto era uma quimera.** Gerei o YAML por substituição de
texto sobre o do `14B` e a ordem das substituições quebrou o ancoradouro:
trocar o nome do arquivo primeiro também o trocou dentro da URL, e a
substituição da URL inteira falhou em silêncio. Resultado:
`huggingface.co/Qwen/Qwen3-14B-GGUF/resolve/main/gpt-oss-20b-MXFP4.gguf`,
404 nas quatro tentativas, e a fase caiu. A conferência não pegou porque
conferi o caminho no `-m` e não a URL.

**2. Um motor por nó é restrição de CPU, não só de medição.** O `node6` já
tinha o `motor-4b` reservando 1.000 m; com o 20b pedindo outros 1.000 m o
pod ficou `Pending` com `Insufficient cpu`. Movi o `4B` para o `node4`.
A regra "um pod por nó" do projeto, que existia por causa da banda de
memória, também é o que o agendador exige.
