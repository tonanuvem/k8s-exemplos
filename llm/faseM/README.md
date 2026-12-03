# Fase M — FinOps: o que custa triar um item

Metade desta fase **não precisa de preço**, e é a metade que vale mais.

Custo é proporcional a **nós × relógio**, e como todas as instâncias do
cluster são `r5.large`, a razão entre motores sai direto das medições — imune
a erro de preço, a mudança de tabela e a troca de região.

A outra metade precisa do preço, e ele está em
[`precos.json`](precos.json) **com a data da consulta e a fonte**. A API
`pricing:GetProducts` é negada pela policy do Learner Lab, então a fonte é o
JSON que a própria página de preços sob demanda da AWS consome.

A tabela é gerada por [`custo.py`](custo.py), não escrita à mão: se o preço
mudar, ela se refaz. Número escrito à mão num README envelhece em silêncio.

```sh
python3 custo.py
```

## A tabela, da rota assíncrona

Preço de 01/12/2026: `r5.large` a **US$ 0,126/hora** em `us-east-1`, Linux,
sob demanda.

| motor | nós | relógio/item | **nós × relógio** | **relativo** | US$/item | tok/s | US$/1M tokens |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-1.7B` | 1 | 23,0 s | **23** | **1,0×** | 0,00081 | 6,42 | **5,45** |
| `Qwen3-4B` | 1 | 49,4 s | **49** | **2,1×** | 0,00173 | 2,93 | **11,96** |
| `Qwen3-14B` | 1 | 149,2 s | **149** | **6,5×** | 0,00522 | 1,01 | **34,72** |
| `Qwen3-30B-A3B` TP | 4 | 115,8 s | **463** | **20,1×** | 0,01621 | 4,79 | **29,20** |
| `gpt-oss-120b` PP | 6 | 155,8 s | **935** | **40,6×** | 0,03272 | 1,66 | **126,51** |

## Três leituras

**1. Triar um e-mail no modelo de 59 GiB custa 40,6× o do pequeno.** O PLANO
previa 38,1× por derivação; o medido deu 40,6×. É a previsão mais certeira
que o plano fez — e ela não dependia de preço nenhum.

**2. O MoE vence em dólar, e inverte a ordem.** Por 1M de tokens o
`30B-A3B` custa **US$ 29,20** contra **US$ 34,72** do `Qwen3-14B` — mais
barato **usando quatro nós contra um**. A razão está na coluna ao lado: ele
gera a 4,79 tok/s contra 1,01, porque tem **3B de parâmetros ativos** contra
14B. É o argumento do MoE medido em dinheiro, e ele contradiz a intuição de
que mais nós custam mais.

> Note que as duas unidades discordam de propósito, e as duas estão certas:
> por **nós × relógio** o `14B` é 3,1× mais barato que o `30B`; por **1M de
> tokens** o `30B` é mais barato. A diferença é o que se está comprando — um
> item de triagem ou mil tokens. Para a rota assíncrona, que processa itens,
> a unidade certa é a primeira.

**3. O custo absoluto é irrisório, e isso também é resultado.** Triar um item
no motor mais caro custa **três centavos de dólar**. A decisão de arquitetura
deste projeto nunca foi sobre dinheiro: foi sobre **nós disponíveis** — o teto
de 9 instâncias da conta — e sobre **relógio**, que é o que o aluno sente. Uma
aula que ensinar a escolher modelo por preço de token vai ensinar a coisa
errada para este cenário.

## O que esta fase não responde

O preço vale para **on-demand, us-east-1, na data da consulta**. Não há aqui
Savings Plan, Spot, nem custo de EBS e de transferência — que no caso dos
59 GiB do `gpt-oss-120b` baixados a cada sessão não é desprezível, e fica
registrado como não medido.
