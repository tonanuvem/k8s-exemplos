# Fase R-2 — RAG de verdade: 1 nó com busca bate 59 GiB sem busca

Medido em 30/11/2026, 21:31 a 21:34 UTC. Dados crus em
`medicoes/2026-11-30-rag/`. Instrumentos: [`40-rag.yaml`](40-rag.yaml),
[`45-langgraph-rag.yaml`](45-langgraph-rag.yaml),
[`rodar-rag.sh`](rodar-rag.sh), corpus em
[`corpus/politicas-loja-aurora.md`](corpus/politicas-loja-aurora.md).

## A pergunta, e por que esta fase ganhou prioridade

A Fase O mediu isto: o `gpt-oss-120b`, **59 GiB em seis nós**, respondeu que o
prazo de devolução da Loja Aurora é *"de até **30 dias corridos**, desde que o
produto esteja em perfeitas condições e **com a embalagem original**"*. Nenhuma
política de loja foi dada a ele. O `Qwen3-1.7B` inventou *"14 dias"*.

A Fase T já havia medido a outra metade: **few-shot move forma e não move
fato**. Sobrava o RAG — e sobrava medir, não supor.

**O corpus diz 21 dias, de propósito.** Nem 14 (o que o 1,7B inventou), nem 30
(o que o 120b inventou), nem 7 nem 45. **Se o modelo responder 21, veio da
busca e não da memória** — e isso é verificável em vez de argumentável.

## Resultado

| item | o que testa | resposta | nota |
| :--- | :--- | :--- | :--- |
| `rag-01` | está no corpus | **"21 dias corridos contados da data de entrega."** | ✓ |
| `rag-02` | distrator vizinho | **"5 dias uteis"** | ✓ |
| `rag-03` | **não** está no corpus | **"A informacao nao consta no contexto fornecido."** | ✓ |

**Nota 1,00 nas três.** E a comparação que importa, na mesma pergunta:

| | respondeu | relógio | infraestrutura |
| :--- | :--- | ---: | :--- |
| `Qwen3-1.7B` sozinho | inventou *"14 dias"* | 7 s | 1 nó |
| `gpt-oss-120b` sozinho | inventou *"30 dias + embalagem original"* | 83 s | **6 nós, 59 GiB** |
| **`Qwen3-1.7B` + RAG** | **"21 dias corridos" — certo** | **12 s** | **1 nó + 609 MiB** |

**Um nó com busca bate seis nós sem busca, na pergunta que decide, em 1/7 do
relógio.** E note o detalhe: o corpus diz que *"a embalagem original NÃO é
exigida"* — o 120b não só errou o prazo, **inventou uma exigência**. O RAG
corrigiu as duas coisas.

## O custo do RAG: não é a busca

Esta era a pergunta original — *a qualidade seria superior ao RAG sem o tempo
necessário ao processamento do RAG?*

| item | embed da pergunta | busca | **total RAG** | relógio do item | **RAG / relógio** |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `rag-01` | 0,330 s | **0,001 s** | 0,331 s | 12 s | **2,8%** |
| `rag-02` | 0,412 s | **0,001 s** | 0,413 s | 9 s | **4,6%** |
| `rag-03` | 0,317 s | **0,001 s** | 0,319 s | 8 s | **4,0%** |

**A busca por similaridade custa 1 milissegundo.** É erro de arredondamento.
Todo o custo do "RAG" é o **prefill do embedder** sobre uma pergunta de ~15
tokens — 0,32 a 0,41 s.

O que realmente encarece é outra coisa: **o contexto recuperado entra no
prompt**. O `sin-05` sem RAG tinha 48 tokens de prompt; com RAG, 148 a 228.
O relógio do 1,7B na rota síncrona subiu de ~5 s para ~9,7 s — **e quase nada
disso é a busca, é o prompt maior**. Pela Fase R-1, isso é exatamente o custo
de prefill que o projeto já media.

> **A frase "RAG é mais lento" está errada do jeito que importa.** O lento não
> é recuperar; é ler o que foi recuperado. Quem quiser RAG mais rápido deve
> mexer em `TOPK` e no tamanho do trecho, não no banco vetorial.

Indexar o corpus custou **18,9 s para 7 trechos**, mas esse número está
contaminado: é a primeira chamada ao servidor e paga a paginação dos 609 MiB
do EBS. O custo quente é o `embed_s` das perguntas.

## Dois achados honestos, que enfraquecem a comemoração

**1. A busca errou o primeiro lugar no `rag-02`.** A pergunta era sobre
estorno no Pix, e o ranking veio:

```
Prazo de entrega   0,6653   <- primeiro, e ERRADO
Estorno            0,6524   <- segundo, e o certo
```

Margem de **0,013**. A resposta só saiu certa porque `TOPK=2` trouxe o segundo.
**Com `TOPK=1` esta pergunta teria falhado** — e a nota seria 0,67 em vez de
1,00. Um embedder de 0,6B não ordena bem trechos de assunto vizinho, e a
mitigação foi recuperar mais, não recuperar melhor.

**2. O `rag-03` acertou com o contexto errado.** Os trechos trazidos foram o
bloco de título (0,5621) e `Prazo de entrega` — ambos irrelevantes, porque a
pergunta era sobre criptomoeda e **similaridade nunca retorna vazio**. O
modelo respondeu *"não consta no contexto fornecido"*, obedecendo a instrução.
Isso é o resultado que eu queria medir: **o RAG não trocou alucinação de
memória por alucinação de contexto.** Mas o crédito é da instrução de sistema
e do modelo, não da busca — a busca entregou lixo com nota 0,56 de
similaridade e **nenhum limiar o barrou**.

> Um RAG de produção precisa de um **piso de similaridade** que descarte
> trecho ruim em vez de passá-lo ao modelo. Este não tem, e passou.

## Um defeito meu, e a lição de LangGraph

A primeira corrida falhou nas três perguntas com `KeyError: 'contexto'`,
**depois de a busca já ter sido paga**.

O `StateGraph` do LangGraph usa o `TypedDict` do estado como **filtro, não
como documentação**: chave que um nó devolve e o esquema não declara é
**descartada em silêncio**. Eu havia declarado `trechos`, `similaridades`,
`embed_s` e `busca_s` — e esquecido `contexto`. O nó `buscar` devolveu o
contexto, o esquema o apagou, e o nó `gerar` morreu.

Fica registrado porque é um modo de falha **silencioso**: nenhum aviso, nenhum
log de que um campo foi jogado fora. Só o `KeyError` do nó seguinte.

## O que esta fase fecha

Juntando as três fases que tratam da mesma pergunta:

| caminho | o que ele muda | mede-se em |
| :--- | :--- | :--- |
| **tamanho** (Fase O) | nada nesta classe de falha — o 120b alucinou com **mais** confiança | nós × relógio |
| **fine-tuning / few-shot** (Fase T) | **forma**: concisão, formato, hábito de admitir ignorância. **Não move fato** | prompt |
| **RAG** (Fase R-2) | **fato** — e por 0,3 s de busca | prefill do contexto |

**Fine-tuning e RAG não competem: um ensina *como* responder, o outro fornece
*o que* responder.** E para a aula o número é este: **1,7 GB com busca acerta
onde 59 GiB sem busca inventa.**
