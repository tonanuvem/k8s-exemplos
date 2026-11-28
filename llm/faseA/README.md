# Fase A — 4 ranks de inferência distribuída

`Qwen3-30B-A3B` (Q4_K_M, **17,3 GiB**) rodando repartido entre **4 r5.large**,
com o coordenador no `node5`. Subir com `sh aplicar.sh` no master.

```
node1..node4   ggml-rpc-server  (os 4 ranks)
node5          llama-server     (coordenador, lê o GGUF local, serve HTTP)
```

## O modelo está de fato distribuído

A prova não é o log — é a RAM de cada máquina:

| rank | nó | RAM do pod |
| :--- | :--- | ---: |
| rank1 | node1 | 4.886 MiB |
| rank2 | node2 | 4.342 MiB |
| rank3 | node3 | 4.342 MiB |
| rank4 | node4 | 4.442 MiB |
| | **total** | **~18,0 GiB** |

Casa com o GGUF de 17,3 GiB mais overhead. E **nenhum nó isolado daria conta**:
o `r5.large` tem 14,3 GiB úteis.

## Medições (2026-11-27)

| Métrica | Valor |
| :--- | :--- |
| TTFT | **0,30 s** |
| Geração | **4,09 tok/s** |
| Prefill medido pelo motor | 5 tokens em 1,06 s (212 ms/token) |
| Decode medido pelo motor | 40 tokens a 3,85 tok/s |

> **Este número estava certo.** Na Fase B eu o "corrigi" para ~11 ms/token,
> achando que os 212 ms eram medição fria. Era o contrário: os 11 ms/token
> vinham de **reaproveitamento de KV cache** (prompt repetido no mesmo slot do
> `llama-server`), e os 212 ms/token eram prefill de verdade. Re-medido com
> nonce aleatório em cada prompt, o prefill do `llama.cpp` dá **162 ms/token**
> com 47 tokens e **111 ms/token** com 2.040 — mesma ordem de grandeza.
> O decode se confirma em **4,01 tok/s**. Ver a retratação em
> [`../faseB/README.md`](../faseB/README.md).

O plano estimava **~5 tok/s** para um MoE de ~3B ativos em 4 ranks. Medido:
**4,09**. A estimativa estava certa na ordem de grandeza — e, sendo MoE, isso
contra os ~0,6 tok/s previstos para um denso de footprint parecido.

## A armadilha de medir TTFT em modelo híbrido

Primeira medição deu **TTFT de 37 s** com prompt de 10 tokens — número que não
tem como ser prefill. A causa:

O `Qwen3` é híbrido e gera um bloco de raciocínio **antes** da resposta. No
`llama.cpp` esse bloco sai em `reasoning_content`, separado do `content`, e o
`.content` do LangChain não o inclui. Pior: **no streaming ele não chega como
chunk nenhum** — só aparece na resposta não-streamada. Verificado: 726
caracteres de `reasoning_content` contra 307 de `content`, 234 tokens gerados
no total.

Então um TTFT ingênuo cronometra ~140 tokens invisíveis: **37 s onde o prefill
real é 0,3 s**, um fator de 100.

Instrumentar o stream não resolve, porque não há o que instrumentar. A correção
é desligar o raciocínio **nas medições**, o que o LangGraph faz por padrão:

```python
extra_body={"chat_template_kwargs": {"enable_thinking": False}}
```

Com `PENSAR=true` no Deployment do LangGraph o raciocínio volta — melhor para
uso real, inútil para medir.

> **Regra para as próximas fases:** todo número de TTFT deve dizer se o
> raciocínio estava ligado. Comparar engines com esse flag divergente mede o
> template do modelo, não a engine.

## As imagens oficiais não têm RPC

Ver [`00-binarios.md`](00-binarios.md). Resumo: nem `:server` nem `:full`
trazem `ggml-rpc-server` ou `libggml-rpc.so` — a flag `--rpc` existe no parser
mas o backend não está compilado. Os binários vêm da release do GitHub
(`b12818`) via `initContainer`, e a imagem oficial entra só pelas bibliotecas
de sistema (o `ggml-rpc-server` precisa de `libgomp.so.1`, ausente no
`ubuntu:24.04` puro).

Rank e coordenador usam **o mesmo build**: o protocolo RPC do llama.cpp não
garante compatibilidade entre builds diferentes.

## A camada de cima não mudou

O coordenador herda o label `app: motor` e responde no **mesmo Service**
`motor:8080` do motor provisório da fase 2. Trocar 1 nó com 0,5B por 4 ranks
com 30B custou uma variável de ambiente:

```bash
kubectl -n llm set env deploy/langgraph MOTOR_MODELO=qwen3-30b-a3b
```

n8n e LangGraph não mudaram uma linha — é a portabilidade que o plano pedia,
agora verificada e não só afirmada.

## Pendências

- O `-ngl 99` manda todas as camadas para os ranks, mas o log desta versão não
  imprime a divisão; a conferência foi pela RAM dos pods. Para auditar camada
  por camada seria preciso subir a verbosidade.
- Falta medir **prompt longo** (RAG), que é o que estressa prefill e rede.
  Virou a pendência mais importante: a Fase B mostrou que é justamente no
  prefill que as duas engines se invertem.
- Falta o baseline de **1 nó** (`Devstral-Small-2-24B`) para dimensionar o
  ganho.
- O `distributed-llama` foi medido na [Fase B](../faseB/README.md), e **ganha em
  tudo**: +44% de geração com prompt curto e **2,6×** com 2.040 tokens, prefill
  empatado. A primeira comparação dizia "PP 12× mais rápido no prefill" e está
  retratada: era cache de KV, não prefill.
- O que decide é a degradação com contexto: a geração daqui cai **52%** de
  prompt curto para 2.040 tokens (4,01 → 1,91 tok/s), contra 15% no TP. Em
  pipeline a atenção sobre o KV longo atravessa os ranks em sequência.
