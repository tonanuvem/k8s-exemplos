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

# Bloco 1 — sem cluster  ·  **FECHADO em 03/12/2026**

> Os dez itens estão feitos e empurrados. O que resta do Bloco 1 exige
> cluster: **construir** os fluxos do n8n (a especificação está pronta em
> [`n8n/README.md`](n8n/README.md), mas JSON de fluxo escrito à mão não é
> verificável) e **validar** todo o instrumento novo, que ainda não rodou
> contra um cluster nenhum — é o item 2.0.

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

## 1.11 — `--referencia`: comparar com a medição de referência  ·  **feito**

Consequência direta da decisão 1. Ver a seção das decisões.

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

## 2.2 — Fase J: o controle do reuso de prefixo  ·  **MEDIDA** em 03/12

A Fase O mediu o reuso **por dentro**: o segundo item sobre o mesmo anexo
chegou com 29 a 81 tokens em vez de 694, e o prefill caiu de 233 s para 12 s.
Faltava o **controle**: `EMBARALHAR=1`, que quebra o agrupamento por anexo.

> **Previsão registrada:** embaralhada, a vazão assíncrona do `1.7B` cai dos
> **156,5 itens/hora** medidos para a faixa de **100 a 120** — porque o ganho
> de prefixo desaparece, mas o prefill do `1.7B` é pequeno em termos
> absolutos. No `14B`, onde o prefill domina, a queda será **proporcionalmente
> maior**.

**Medido** ([`faseJ/README.md`](faseJ/README.md)), os dois braços partindo de
cache vazio: o `1.7B` caiu de 153,8 para **111,1 itens/hora** — dentro da
faixa prevista. Mas o `4B` **não se moveu** (72,0 → 71,4), e a previsão de que
a queda seria proporcional ao peso do prefill está **errada**.

O que decide não é a ordem, é `prefixos distintos × réplicas`. O cache do
`llama-server` guarda mais de um prefixo, e a bateria tem só **dois** anexos:
o prefill se paga uma vez por prefixo **por réplica** — a ordem decide só
*quais* itens pagam. O `cached_tokens` mede isso nos dois braços:

| motor | réplicas | prefills agrupado | prefills embaralhado | teto |
| :--- | ---: | ---: | ---: | ---: |
| `4B`   | 1 | 2 | **2** | 1 × 2 = 2 |
| `1.7B` | 2 | 2 | **4** | 2 × 2 = 4 |

O `4B` pagou dois nos **dois** braços: embaralhar trocou *quem* paga, não
*quantos*. O −0,8% não é "quase nada", é exatamente nada com a causa medida.

A lição virou outra, e é mais útil para a aula: **replicar a rota assíncrona
fragmenta o cache de prefixo**. Duas réplicas do `1.7B` rendem menos que o
dobro de uma quando os itens compartilham anexo.

E isso **tensiona a recomendação da Fase G** ("uma réplica por nó"), que foi
medida na rota **síncrona**, onde o prompt tem ~60 tokens e não há prefixo que
valha reusar. Na assíncrona com anexo compartilhado a conta é outra: escalar
horizontalmente custa o prefill que cada réplica nova tem de pagar por conta
própria. Vale como exercício de aula — pedir a previsão ("embaralhar piora,
certo?"), medir, e descobrir que depende de quantas réplicas a rota tem.

A primeira tentativa, na fila, não valeu: rodou logo depois da Fase I nos
mesmos `llama-server` e mediu o cache quente — a rodada "de controle" saiu
**70% mais rápida** que o caso base. Rodada de controle mais rápida que o caso
base é instrumento medindo outra coisa, não resultado surpreendente.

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

# As três decisões, respondidas em 02/12

## 1. O aluno **roda** a bateria, e compara com a medição de referência

Decidido. Cada aluno roda no próprio ambiente e compara com o que já foi
medido em 30/11 — as sete baterias guardadas viram a **referência** que vai
junto com o lab.

**Consequência, já implementada:** o `avaliar.py` ganhou `--referencia`. Sem
isso a comparação seria "olhar duas tabelas lado a lado", que é exatamente
onde o erro de leitura mora. Ele compara o que **sobrevive à troca de
instrumento** — relógio por item e acerto objetivo — e **não** compara TTFT
nem tps entre corridas de instrumentos diferentes, que foi o que tornou o
TTFT da Fase O incomparável com o da O-b. Diferença de relógio abaixo de 15%
conta como igual, porque o lab varia sozinho.

```
python3 avaliar.py --resultados ~/resultados-fase-I \
                   --referencia  llm/faseI/medicoes/2026-11-30-4b
```

Isso também dá de graça uma coisa que o plano não tinha: **30 réplicas
independentes** do mesmo experimento, uma por aluno. A dispersão entre alunos
é um dado que nenhuma corrida nossa produz.

## 2. A nota entra na aula — mas **não como manchete**

A pergunta era "a nota ou o 'acertou a ironia?'". A resposta é que os dois
têm trabalhos diferentes, e trocar um pelo outro perde.

**O que a nota é.** Média ponderada de cinco indicadores: Q1 acerto objetivo
(0,35), Q2 gabarito (0,25), Q5 fidelidade ao anexo (0,20), Q4 formato (0,10),
Q3 não disse o proibido (0,10). Um número por motor por rota.

**Por que ela não serve de manchete**, e são três razões independentes:

1. **Ela mistura coisas de naturezas diferentes.** Acertar o fato (Q1) e
   obedecer o formato (Q4) entram na mesma média. Um modelo pode subir a nota
   formatando bem enquanto erra o fato — e foi o que o `1.7B` fez na Fase I:
   Q4 = 1,0 (formato perfeito) com Q1 = 0,33.
2. **Com 5 perguntas por rota, uma resposta vale ~20 pontos.** Então 0,82
   contra 0,84 é empate, e o aluno que lê a tabela sem esse aviso conclui que
   o `30B-A3B` "ganhou" do `14B`. Não ganhou.
3. **Ela esconde onde o modelo falhou.** 0,82 não diz se foi a ironia, o
   formato ou a alucinação.

**Por que "acertou a ironia?" também não basta sozinho.** É uma pergunta só.
Separa bem (`1.7B` não, `4B` não, `14B` não, `30B` sim, `120b` sim), é
auditável a olho em cinco segundos, e é ótima como **discriminador** — mas um
modelo pode acertar a ironia e ser ruim em todo o resto.

**O arranjo que proponho, que não é meio-termo:**

| peça | papel na aula |
| :--- | :--- |
| **tabela pergunta por pergunta** | a **manchete**. Já é gerada, e mostra *onde* cada motor falhou |
| **nota** | resumo, sempre com o `min/med/max` ao lado e com a regra impressa junto: *diferença de uma resposta lê-se como empate* |
| **"acertou a ironia?"** | o **slide**: uma linha, cinco motores, sim ou não |

E o **item 1.6 do Bloco 1 existe para consertar a razão 2**: com 2 a 3
critérios por pergunta, o peso de uma resposta cai de ~20 pontos para ~7, e a
nota passa a suportar comparação mais fina. Sem ele, a nota continua sendo um
número que só distingue diferença grande — e aí é honesto dizer isso em vez
de fingir precisão.

## 3. O `gpt-oss-120b`: **não cabe em 10 min**, e os números são medidos

| etapa | medido em 30/11 | evitável? |
| :--- | ---: | :--- |
| download de 59,03 GiB | **7 min 49 s** | **não** num lab novo: o `terraform destroy` leva o disco junto |
| subir os 6 ranks | 15 s | não |
| **carga do modelo pelos ranks** | **16 min 56 s** | não, e é a maior parcela |
| bateria, 5 itens, `reasoning_effort: low` | **13 min 0 s** | sim, encurtando a bateria |
| **total, do zero** | **~38 min** | |

A carga de 16 min 56 s é maior que o download, o que descarta o disco como
gargalo: 59 GiB em 1.016 s dá 59 MB/s, contra os 141 MB/s que o download
tirou da internet. O que sobra é a distribuição dos tensores pela rede para
os seis ranks.

**Três formas de encaixar, em ordem de recomendação:**

**(a) O professor pré-carrega, e a aula vê só a bateria.** Os 25 minutos de
download e carga rodam antes da aula, desatendidos. A aula vê **13 min** de
bateria com o motor já no ar. É o melhor uso do tempo de aula e mostra a
coisa ao vivo.

**(b) Dois itens em vez de cinco: 8 min 30 s, e cabe nos 10.** Medido:
`pag-01` (prefixo frio) 264 s mais `pag-02` (prefixo quente) 123 s = 6 min
27 s, mais ~2 min de aquecimento. E **não perde nada**, porque a decisão 1 já
diz que o aluno compara com a referência — os outros três itens estão
medidos e guardados. De quebra, esses dois são justamente o par que mostra o
reuso de prefixo.

**(c) Medição guardada, sem rodar.** A tabela da Fase O e da O-b já responde
tudo. Custa zero e perde o impacto de ver 59 GiB em seis nós trabalhando.

**O que eu faria:** (b) na aula, com (a) como plano se houver tempo de
preparação — e deixando claro que o custo real do modelo não é a bateria, são
os **25 minutos de infraestrutura** que ninguém vê. Esse número é, ele mesmo,
um resultado: o modelo de 59 GiB cobra meia hora antes de responder a
primeira pergunta.

# Resumo em uma tabela

| # | item | bloco | depende de | custo |
| :--- | :--- | :--- | :--- | ---: |
| 1.1 | CPU e memória por item | sem cluster | — | **feito** |
| 1.2 | fatia de tráfego por motor (**Fase K**) | sem cluster | — | **feito** |
| 1.3 | raciocínio: guarda → indicador | sem cluster | — | **feito** |
| 1.4 | min/mediana/máx | sem cluster | — | **feito** |
| 1.5 | `error.type` | sem cluster | — | **feito** |
| 1.6 | 31 critérios por pergunta | sem cluster | decisão 2 | **feito** |
| 1.7 | motor no corpo do pedido | sem cluster | — | **feito** |
| 1.8 | fluxos do n8n **especificados** | sem cluster | 1.7 | **feito** (construir exige cluster) |
| 1.9 | manifesto do `gpt-oss-20b` | sem cluster | — | **feito** |
| 1.10 | Fase M, com preço real | sem cluster | — | **feito** |
| 1.11 | `--referencia` no `avaliar.py` | sem cluster | decisão 1 | **feito** |
| 2.0 | subir e validar | lab | 1.1–1.6 | 20 min |
| 2.1 | **Fase S — `gpt-oss-20b`** | lab | 1.9 | 20 min |
| 2.2 | **Fase J — controle do prefixo** | lab | 2.0 | **medida 03/12** |
| 2.3 | **Fase R-3 — `TOPK` e piso** | lab | 2.0 | 10 min |
| 2.4 | **Fase U — juiz × gabarito** | lab | 2.0 | 10 min |
| 2.5 | **Fase N — caos** | lab | 1.5, e **por último** | 15 min |
