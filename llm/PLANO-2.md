# Plano 2 — o que falta fazer

Escrito em 02/12/2026, depois de fechar I, I-b, T-3, O, O-b, Q, R-1 e R-2, e
de avaliar o padrão de observabilidade da indústria.

Junta num lugar só o que está pendente em três documentos:
[`PLANO.md`](PLANO.md) (fases J a N, planejadas e **nunca rodadas**),
[`BALANCO-E-PROXIMA-ETAPA.md`](BALANCO-E-PROXIMA-ETAPA.md) (o bloqueio do
n8n) e [`OBSERVABILIDADE-PADRAO.md`](OBSERVABILIDADE-PADRAO.md) (o que trazer
do padrão).

A regra do projeto continua: **previsão registrada antes de medir**, inclusive
quando a previsão é de que vai dar errado.

## O princípio que organiza este plano

**O lab está destruído.** Subir custa dinheiro e tempo, e a sessão expira
sozinha. Então o plano separa o que roda **sem cluster** — que é a maior
parte, e pode ser feito agora — do que exige **uma sessão de lab**, que deve
ser batida de uma vez e na ordem certa.

| bloco | onde roda | tempo |
| :--- | :--- | ---: |
| **1** — instrumento e fluxos | repositório, sem cluster | — |
| **2** — a próxima sessão de lab | cluster, uma sessão | **~90 min** |
| **3** — depois, se houver tempo | cluster | ~40 min |

---

# Bloco 1 — sem cluster

Tudo aqui é código e documento. Pode ser feito hoje, e **tem de vir antes** do
Bloco 2: medição com instrumento velho é medição jogada fora.

## 1.1 — CPU e memória por item  ·  *o melhor achado da avaliação*

Num lab cuja premissa é **inferência em CPU sem GPU**, não registrar CPU é um
buraco. A Fase H já observou de passagem: os ranks ficaram em **~300 m de CPU
de 2 núcleos** gerando a 1,94 tok/s — 120B de pesos, 12 vCPU somados, e o
processador **ocioso**. O gargalo é banda de memória, não cálculo.

Hoje isso é um parágrafo. Com amostragem por item, vira gráfico.

- o `metrics-server` **já roda** no `kube-system` desde a criação do cluster;
- amostrar `kubectl top pod` e `kubectl top node` no início e no fim de cada
  item, e gravar `cpu_m` e `mem_mi` no mesmo JSON de resultado;
- quem amostra é o `bateria.sh` (fora do caminho medido), não o LangGraph.

> **Previsão registrada.** Todos os motores ficarão **abaixo de 60% dos 2.000 m
> disponíveis** durante a geração, e a ocupação **não** crescerá com o tamanho
> do modelo — porque o que satura é a memória. Se algum motor passar de 80%, a
> régua de parâmetros ativos tem uma exceção que ainda não encontramos.

## 1.2 — A fatia de tráfego por motor

Temos um roteador (o nó `classificar`, `len(prompt) < 200`) e **nunca
registramos como ele dividiu o tráfego**. Hoje a aula *afirma* que ele
funciona. Gravar `rota_escolhida` por item fecha a **Fase K**, que está
planejada desde 29/11 e nunca produziu número.

## 1.3 — Raciocínio: de guarda a indicador

O `n8n/README.md` ainda diz que `tokens_raciocinio` *"tem de ser zero"*. A
Fase O derrubou: **74% dos tokens gerados** do `gpt-oss-120b` são raciocínio.
Mover a coluna das guardas para a tabela de velocidade, e corrigir o texto.

## 1.4 — `min / mediana / máx` ao lado da média

Com `n = 5`, histograma seria teatro — mas a média já escondeu duas coisas
num único dia: o `tps` derrubado por **uma** resposta de 1 token, e o TTFT
"fora do SLA" por causa do **primeiro item** paginando o EBS. Três números a
mais por linha resolvem, e cabem em `n = 5`.

## 1.5 — `error.type` de baixa cardinalidade

Nosso `erro` é texto livre. A **Fase N** precisa contar erro **por classe**.
Trocar antes dela é barato; depois, não.

## 1.6 — Dois a três critérios por pergunta

A nossa fraqueza metodológica mais citada: com 5 perguntas por rota, **uma
resposta vale 20 pontos**. O `pag-02` já escapa disso sem ter sido planejado
(seis rótulos viram "4/6"); as perguntas `sin-*` não.

Escrever 2–3 critérios verificáveis por pergunta baixa o peso de cada resposta
para 6 ou 7 pontos. **Não precisa de juiz** — os critérios continuam checados
por mecanismo. A frase em linguagem natural entra ao lado, para o aluno ler o
que está sendo cobrado sem abrir o Python.

> **Cuidado que isto exige, e que não vale ignorar.** Mudar o gabarito muda as
> notas históricas, e isso é diferente de consertar um comparador: um conserto
> corrige um veredicto errado, uma granularidade nova **redefine a escala**.
> Então a `nota` atual **fica como está**, e a nova entra ao lado como
> `nota_criterios`. Publicar as duas em paralelo é, ele mesmo, um resultado:
> mostra se granularidade muda alguma conclusão ou só muda os números.

## 1.7 — O desbloqueio do n8n: motor no corpo do pedido

Hoje os fluxos chamam `langgraph-rapido` e `langgraph-esperto` por **URL
fixa**. Os quatro motores medidos depois não existem para o n8n.

Fazer o `/run` aceitar o motor no corpo: um fluxo atende os seis, o aluno
escolhe num campo em vez de editar YAML, e os cinco LangGraph viram um.

A razão que barrava isso era comparabilidade — **e ela caiu**: o instrumento
já mudou dia 30/11 (a captura de raciocínio obrigou a trocar o cliente HTTP) e
as seis baterias foram reavaliadas depois. Mexeu em um número.

## 1.8 — Os fluxos do n8n

| fluxo | estado | o que fazer |
| :--- | :--- | :--- |
| `chat-sincrono` | rodou, **sem gravar** | o nó `Gravar` está na especificação e não no export |
| `comparar` | **não existe** | mesma pergunta, dois caminhos lado a lado: direto e via RAG. É o contraste mais forte do projeto e hoje roda por script |
| `bateria` | **não existe** | especificado nó por nó desde 29/11; substitui o `bateria.sh` e dá a barra de progresso que o terminal não dá |
| `painel` | **não existe** | lê os JSON e monta a tabela, fechando o ciclo sem ssh |

## 1.9 — Manifesto do `gpt-oss-20b`

`gpt-oss-20b-MXFP4.gguf`, **12.109.566.624 bytes = 11,28 GiB**, conferido na
API do HuggingFace. Vai no `node5` ou `node6` (os de disco de 80 GB; os
`node1`–`node4` têm 10 GB e não cabem). Modelado sobre o `17-motor-14b.yaml`.

## 1.10 — Fase M, a metade que não precisa de cluster

Metade da Fase M **já está medida**: custo é `nós × relógio`, e as razões
saem das tabelas. A outra metade precisa de preço da **calculadora da AWS**
(`pricing:GetProducts` é negada pela policy do lab) e entra como
`faseM/precos.json` **com a data da consulta**. É trabalho de planilha, não de
cluster.

---

# Bloco 2 — a próxima sessão de lab

Uma sessão, nesta ordem. A ordem não é arbitrária: valida o instrumento antes
de gastar nele, e deixa por último o que pode quebrar o cluster.

## 2.0 — Subir e validar  ·  ~20 min

Subir infra, cluster e o Arranjo C (`1.7B` + `4B` + `14B`), e rodar **duas
perguntas** só para conferir que `cpu_m`, `mem_mi`, `rota_escolhida` e
`nota_criterios` aparecem preenchidos. Duas perguntas custam 1 minuto e
evitam descobrir instrumento quebrado depois de 20 minutos de bateria — que
foi exatamente o que aconteceu na primeira corrida da Fase R-2.

## 2.1 — Fase S: `gpt-oss-20b`  ·  ~20 min  ·  1 nó

O melhor teste que sobrou, por três razões independentes.

**É a demonstração mais limpa da régua de parâmetros ativos.** O arquivo é
**1,35× maior** que o do `Qwen3-14B` (11,28 contra 8,38 GiB) e tem **um
quarto** dos ativos (3,6B contra 14B).

> **Previsão registrada:** `k` entre 11,6 (âncora do `4B`) e 14,0 (âncora do
> `14B`) → **3,2 a 3,9 tok/s**, contra **1,00** medido no `14B` e **1,94** no
> `gpt-oss-120b`. Ou seja: **o arquivo maior roda ~3,5× mais rápido.**

**É irmão de um modelo que já medimos**, então a comparação com o
`gpt-oss-120b` (nota 0,97, e 1,00 com `reasoning_effort: low`) isola escala.
A alavanca do `reasoning_effort` vale nele igual.

**E a Elastic publicou um veredicto que dá para contradizer:** na matriz dela
o `gpt-oss-20b` é **Poor em 4 das 8 tarefas**, enquanto o `120b` é Excellent
em quase todas.

> **Previsão registrada:** na **nossa** bateria de triagem ele fica **acima de
> 0,80** — perto do `4B` e do `14B`, não perto de "Poor". Se acontecer, está
> medido que **nota de benchmark não transfere entre tarefas**. Se ele
> desabar, a matriz acertou e a lição é a outra.

## 2.2 — Fase J: o controle do reuso de prefixo  ·  ~15 min

A Fase O mediu o reuso **por dentro**: o segundo item sobre o mesmo anexo
chegou com 29 a 81 tokens em vez de 694, e o prefill caiu de 233 s para 12 s.
Falta o **controle**: `EMBARALHAR=1`, que quebra o agrupamento por anexo.

> **Previsão registrada:** embaralhada, a vazão assíncrona do `1.7B` cai dos
> **156,5 itens/hora** medidos para a faixa de **100 a 120** — porque o ganho
> de prefixo desaparece, mas o prefill do `1.7B` é pequeno em termos
> absolutos. No `14B`, onde o prefill domina, a queda será **proporcionalmente
> maior**.

Junto: conferir no `--help` do build `b12818` os nomes reais de
`--cache-reuse` e `--slot-save-path` **antes** de escrever qualquer manifesto.
Este projeto já perdeu uma medição por presumir comportamento de parâmetro.

## 2.3 — Fase R-3: `TOPK` e o piso de similaridade  ·  ~10 min

Dois buracos que a Fase R-2 deixou explícitos, e cada um é exercício de aula.

**`TOPK=1` contra `TOPK=2`.** No `rag-02` a busca **errou o primeiro lugar**
(`Prazo de entrega` 0,6653 acima de `Estorno` 0,6524, margem de **0,013**) e
só acertou porque o segundo trecho veio junto.

> **Previsão registrada:** com `TOPK=1` o `rag-02` **falha**, e a nota cai de
> 1,00 para **0,67**.

**O piso de similaridade.** O `rag-03` acertou **com contexto irrelevante**:
a busca trouxe o bloco de título a 0,56 para uma pergunta sobre criptomoeda,
porque similaridade nunca retorna vazio. O crédito foi da instrução e do
modelo, não da busca.

> **Previsão registrada:** com piso em 0,60, o `rag-03` passa a receber
> **contexto vazio** e continua respondendo "não consta" — e aí o acerto passa
> a ser **da busca**, não apesar dela.

## 2.4 — Fase U: o juiz-LLM concorda com o gabarito?  ·  ~10 min

Temos o que a Elastic não tem: **gabarito determinístico** e ~110 respostas
cruas já gravadas. Então dá para medir o que quase ninguém mede — rodar os
nossos motores como **juiz** sobre as respostas guardadas e comparar com o
veredicto mecânico.

Sai em número: concordância por motor-juiz, viés de generosidade, e
autoavaliação (o motor julgando a **própria** resposta).

> **Previsões registradas:** (a) o juiz **aprova mais** que o gabarito; (b) a
> concordância cresce com o tamanho do juiz; (c) o motor é **mais generoso
> consigo mesmo** do que com os outros.

Custo de infraestrutura: **zero**. As respostas estão no repositório e os
motores já sobem pelo `fechar.sh`.

## 2.5 — Fase N: caos  ·  ~15 min  ·  **por último**

Derrubar um rank com a fila cheia. Por último porque pode quebrar o cluster e
não deve rodar antes de os números estarem publicados.

> **Mudança em relação ao `PLANO.md`, e ela economiza 25 minutos.** Lá a fase
> rodava com o `gpt-oss-120b` nos seis ranks — o que custa 7 min 49 s de
> download e **16 min 56 s de carga** só para então matar um pod. Mas a
> pergunta é sobre o **`llama.cpp` RPC**, não sobre o modelo: se o coordenador
> se recupera quando um rank morre não depende de quantos bilhões de
> parâmetros estão carregados. Então roda com o **`Qwen3-1.7B` em 2 ranks
> RPC** — sobe em menos de um minuto e responde a mesma pergunta.

> **Previsão registrada (do `PLANO.md`, mantida):** o `llama.cpp` RPC
> estabelece as conexões no carregamento e não faz re-sharding. O item em
> curso morre; o coordenador **não** se recupera sozinho nem quando o rank
> volta; é preciso reiniciar o coordenador. O arquivo por tarefa mostra em
> qual item a falha entrou, e a fila retoma o resto.

---

# Bloco 3 — depois, se houver tempo

| fase | o que é | custo |
| :--- | :--- | ---: |
| **Fase L** | concorrência — **rebaixada**: a aula tem um ambiente por aluno, então a concorrência real é 1. Continua válida como "e se um dia compartilharem?", mas não decide mais nada | ~20 min |
| **Fase O com `20b` + `120b`** | os dois irmãos na mesma sessão. Cabe no disco (11,28 + 63,4 = 74,7 de 80 GB), mas são **arranjos exclusivos** — o `120b` quer os seis nós | ~45 min |
| `Qwen3-30B-A3B` em **PP** | a rodada B da Fase K: o mesmo modelo na outra topologia | ~20 min |

---

# O que **não** será feito, e por quê

| | razão |
| :--- | :--- |
| renomear nosso esquema para `gen_ai.*` | quebraria mais de 110 medições; fica a **tabela de mapeamento** |
| integrações da Elastic | são todas para **API hospedada**; nenhuma enxerga nosso `llama.cpp` |
| Elastic/Kibana no cluster | competiria por CPU com os motores e **contaminaria a medição que o painel existe para mostrar** |
| custo em dólar por token como indicador principal | nossa unidade é `nós × relógio`, escolhida para **não depender de preço** |
| trocar o gabarito por juiz-LLM | perderíamos reprodutibilidade e a capacidade de achar erro do próprio avaliador — cinco defeitos de comparador foram achados assim esta semana |
| `Gemma-3-27b` / `Mistral-Small-24B` | cabem no disco e **não no relógio**: ~0,5 tok/s pela régua |
| `DeepSeek-V3.1`, `Llama-3.3-70B`, `Llama-4-Maverick`, `Qwen2.5-72B` | não cabem **nem no cluster inteiro** |
| construir o mundo antes de perguntar (synthtrace) | quebraria a comparabilidade e não compra nada com anexo fixo |

---

# As três decisões que são suas, não minhas

Não são trabalho — são escolhas de desenho de aula que mudam o que vale a pena
construir no Bloco 1.

1. **O aluno roda a bateria ou lê uma já rodada?** Rodar ensina mais e custa
   15 a 20 min por fase. Ler compara mais fases no mesmo tempo.
2. **A nota entra na aula?** Ela é defensável para diferença grande e enganosa
   para diferença pequena. Talvez o indicador de aula deva ser *"acertou a
   ironia?"* em vez de uma média — e o item 1.6 existe justamente para dar
   essa granularidade.
3. **O `gpt-oss-120b` entra como quê?** Medição guardada, vídeo, ou os 46
   minutos ao vivo como a demonstração que justifica todo o resto.

---

# Resumo em uma tabela

| # | item | bloco | depende de | custo |
| :--- | :--- | :--- | :--- | ---: |
| 1.1 | CPU e memória por item | sem cluster | — | código |
| 1.2 | fatia de tráfego por motor (**Fase K**) | sem cluster | — | código |
| 1.3 | raciocínio: guarda → indicador | sem cluster | — | texto |
| 1.4 | min/mediana/máx | sem cluster | — | `avaliar.py` |
| 1.5 | `error.type` | sem cluster | — | código |
| 1.6 | 2–3 critérios por pergunta | sem cluster | decisão 2 | `perguntas.json` |
| 1.7 | motor no corpo do pedido | sem cluster | — | LangGraph |
| 1.8 | os quatro fluxos do n8n | sem cluster | 1.7 | n8n |
| 1.9 | manifesto do `gpt-oss-20b` | sem cluster | — | YAML |
| 1.10 | Fase M, metade do preço | sem cluster | — | planilha |
| 2.0 | subir e validar | lab | 1.1–1.6 | 20 min |
| 2.1 | **Fase S — `gpt-oss-20b`** | lab | 1.9 | 20 min |
| 2.2 | **Fase J — controle do prefixo** | lab | 2.0 | 15 min |
| 2.3 | **Fase R-3 — `TOPK` e piso** | lab | 2.0 | 10 min |
| 2.4 | **Fase U — juiz × gabarito** | lab | 2.0 | 10 min |
| 2.5 | **Fase N — caos** | lab | 1.5, e **por último** | 15 min |
