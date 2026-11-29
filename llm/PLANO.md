# Plano das próximas fases (Fases I a N)

Escrito em 29/11/2026, depois de fechar as Fases A a H: 103 medições
consolidadas, nove modelos/topologias medidos, a fila `00` a `81` toda `ok`.
**Revisado no mesmo dia** para três decisões que mudam todas as fases abaixo:
a pergunta passa a ter **uma página**, os modelos passam a ser **só os que
ganharam algum cenário**, e o **n8n conduz e registra** todas as baterias.

Este arquivo segue a regra que o resto do projeto segue: **a previsão fica
registrada antes de medir**, inclusive quando a previsão é de que vai dar
errado. Sem isso não há como distinguir um acerto de uma racionalização
escrita depois do resultado.

## O que já está decidido, e não se reabre

| pergunta | resposta | onde |
| :--- | :--- | :--- |
| PP ou TP, um usuário? | **TP**, e a vantagem cresce com o contexto (3,9× em 8k) | [Fase B](faseB/README.md) |
| distribuir modelo que cabe? | **não** — neutro no melhor caso, −29% no pior | [Fases C](faseC/README.md) e [E](faseE/README.md) |
| o que separa as engines sob carga? | ter slots, não pipeline contra tensor | [Fase D](faseD/README.md) |
| muitos usuários? | **réplicas**, 23,48 tok/s agregados | [Fase G](faseG/README.md) |
| o modelo de 59 GiB roda? | sim, 1,94 tok/s em 6 ranks PP | [Fase H](faseH/README.md) |
| como prever o custo de um modelo? | pela régua de **parâmetros ativos** — 4 acertos em 4 | [Fase E](faseE/README.md) |

**O que sobrou é uma pergunta de velocidade e cinco de entrega.** A de
velocidade é o prefill, que domina todo cenário de prompt longo e que nenhuma
escolha de paralelismo resolveu. As de entrega são a camada de cima, o custo e
a resiliência.

---

# As três decisões que valem para as Fases I a N

## 1. A unidade de medida é a pergunta de uma página

As Fases A a H mediram dois tamanhos: prompt curto (45 a 98 tokens) e prompt
longo (1,8 a 2,0 mil tokens, que são ~3 páginas). O resultado do longo fechou
a questão: **3 páginas custam 2 min 26 s no melhor caso e 12 páginas custam
24 min.** Não é lentidão a ser otimizada, é um caso de uso que esta
infraestrutura não atende — e medir mais vezes não muda isso.

Então as fases seguintes adotam **um único tamanho: ~650 tokens, uma página**.
Não é um meio-termo escolhido por gosto; é o maior tamanho cujo relógio ainda
cabe numa aula. O orçamento, derivado das medições já publicadas (prefill em
ms/token × 650, mais 150 tokens de resposta na taxa de geração longa):

| motor | TTFT previsto | geração | **relógio por resposta** | bateria de 30 | custo relativo |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-1.7B`, 1 nó (× 4 réplicas) | 26 s | 36 s | **1 min 2 s** | 31 min | **1,00×** |
| `Qwen3-30B-A3B` TP, 4 nós | 1 min 12 s | 30 s | **1 min 42 s** | 51 min | 1,65× |
| `Qwen3-30B-A3B` PP, 4 nós | 1 min 45 s | 1 min 13 s | 2 min 59 s | 1 h 30 min | 3,60× |
| `Qwen3-4B`, 1 nó (reserva) | 1 min 3 s | 1 min 18 s | 2 min 21 s | 1 h 11 min | 2,28× |
| `gpt-oss-120b` PP, 6 ranks | 4 min 5 s | 1 min 33 s | 5 min 38 s | 2 h 49 min | 9,53× |

A coluna de custo relativo é **nós × relógio**, e por isso **não depende de
preço nenhum**: todas as instâncias são `r5.large`. A mesma resposta de uma
página custa 9,5× mais no modelo de 59 GiB que no de 1,7B. Esse número já é
metade da Fase M, e saiu de graça.

**Uma consequência de método, não de gosto:** com o tamanho do prompt fixo em
todas as famílias de pergunta, **o prefill deixa de ser variável de confusão e
passa a ser constante**. Diferença entre famílias passa a ser diferença de
tarefa, não de tamanho. Para isso as perguntas de conceito também carregam um
anexo de uma página — senão elas seriam curtas e incomparáveis.

## 2. Os modelos são só os que ganharam algum cenário

As Fases A a H mediram nove modelos/topologias. Quatro deles não ganharam
nada e **saem das fases seguintes**:

| modelo | por que sai |
| :--- | :--- |
| `Qwen3-8B` denso | perdeu para o MoE de 30B em velocidade e para o 1,7B em relógio: grande demais para ser rápido, pequeno demais para ser esperto |
| `gemma-4-12B` | o pior caso de todos, e o único que **piora** ao distribuir (−29%) |
| `Qwen3-30B-A3B` PP | o TP é melhor em tudo com o mesmo número de nós; o PP só volta na Fase K, como arquitetura em comparação, não como candidato |
| `Qwen3-4B` | fica de **reserva**: só é medido se a Fase I desqualificar o 1,7B |

Sobram três, um por cenário vencido:

| cenário | motor | fase que o elegeu |
| :--- | :--- | :--- |
| aula, muitos usuários | **4 réplicas de `Qwen3-1.7B`** | [G](faseG/README.md) — 23,48 tok/s agregados |
| qualidade e contexto | **`Qwen3-30B-A3B` TP, 4 nós** | [B](faseB/README.md) — 5,79 tok/s, 3,9× o PP em 8k |
| alcance | **`gpt-oss-120b` PP, 6 ranks** | [H](faseH/README.md) — é o único que existe para 59 GiB |

O `gpt-oss-120b` entra apenas como **teto de qualidade de referência**, num
subconjunto de 6 perguntas: a bateria inteira nele custaria 2 h 49 min.

## 3. O n8n conduz e registra todas as baterias

Até aqui a medição era `sh medir.sh` no master, e o resultado era log de
texto lido por `consolidar.py`. Serviu para infraestrutura; não serve para
qualidade, porque qualidade exige guardar **a resposta inteira** de cada
modelo a cada pergunta, para poder conferir depois.

O desenho está em [`n8n/README.md`](n8n/README.md). O resumo:

- o n8n lê `faseI/perguntas.json`, dispara **uma pergunta por vez** e grava
  **um arquivo por resposta** em `/models/n8n/resultados/<fase>/` — um arquivo
  por resposta, e não um `jsonl` em append, porque assim a bateria fica
  retomável: o fluxo pula a pergunta cujo arquivo já existe;
- cada arquivo tem pergunta, motor, **resposta completa**, as métricas do motor
  (`ttft_s`, `tps`, `tokens`, `prompt_tokens`) e o **relógio medido pelo
  próprio n8n** — a diferença entre os dois é o custo da camada, que a Fase K
  previa em menos de 100 ms e que agora fica medido em vez de presumido;
- o canvas mostra o progresso da bateria sem ninguém abrir SSH, que é o
  "diagrama vivo" que o plano original pede dessa camada.

**Duas decisões de desenho, com a alternativa recusada registrada:**

- **Duas instâncias do LangGraph, não um nó HTTP do n8n.** O `/run` do
  LangGraph tem destino fixo em `MOTOR_BASE_URL` e é o único caminho
  instrumentado que mede TTFT token a token. O nó HTTP Request do n8n não vê o
  primeiro token — só o corpo completo —, então medir por ele **perderia o
  TTFT**, que é metade dos indicadores. Então sobem `langgraph-rapido` e
  `langgraph-esperto`, cada um com seu `MOTOR_BASE_URL`, e o n8n escolhe entre
  os dois. Custa dois pods de 3 m de CPU e 132 MiB no node5, medidos na Fase H.
- **A carga simultânea continua no `concorrencia.sh`.** O n8n executa em fila
  com um worker; 30 requisições "simultâneas" disparadas por ele sairiam
  serializadas e a medição seria falsa. O n8n conduz, coleta e mostra; quem
  gera carga de verdade é o script. Essa fronteira é explícita para não virar
  um resultado errado mais adiante.

---

# Os indicadores

Até a Fase H só havia indicadores de velocidade. As fases de entrega precisam
de qualidade, e qualidade sem definição escrita antes vira opinião depois.

## Velocidade — sete, todos derivados do que o motor e o n8n já reportam

| # | indicador | como sai | por que importa |
| :--- | :--- | :--- | :--- |
| V1 | **TTFT** (s) | `ttft_s` do LangGraph | é a espera que o aluno sente antes de ver qualquer coisa |
| V2 | **prefill, ms/token** | `ttft_s` ÷ `prompt_tokens` | é o único número comparável entre modelos, e é a régua que já acertou 4 previsões em 4 |
| V3 | **geração, tok/s** | `tps` | velocidade de leitura depois que começa |
| V4 | **relógio por resposta** | medido pelo n8n, fim a fim | é o número honesto: inclui rede, camada e fila |
| V5 | **custo da camada** (s) | V4 − (`ttft_s` + `tokens`/`tps`) | previsto <100 ms na Fase K; agora medido |
| V6 | **vazão agregada** | tokens entregues ÷ relógio da bateria | nunca a soma dos `tps` — foi o erro de método mais caro do projeto |
| V7 | **pior caso** | máximo e p95 de V4 | a média esconde o aluno que desistiu |

Dois campos entram como **guarda**, não como indicador: `tokens` (denominador
de tudo) e `tokens_raciocinio`, que **tem de ser zero** — se não for, o
`/no_think` falhou e aquela linha mede raciocínio invisível, não prefill.

## Qualidade — seis objetivos e um desempate

A escolha de fundo: **o que decide tem de ser verificável por máquina.** Juiz
modelo entra, mas só desempata, e o viés fica registrado antes.

| # | indicador | como sai | escala |
| :--- | :--- | :--- | :--- |
| Q1 | **aceitação de máquina** | `kubectl apply --dry-run=server` no YAML da resposta: o servidor aceita ou recusa | 0 / 1 |
| Q2 | **cobertura do gabarito** | fração dos termos de `deve_conter` presentes | 0 a 1 |
| Q3 | **erro proibido** | nenhum termo de `nao_deve_conter` aparece (ex.: `apiVersion: v1` num Deployment) | 0 / 1 |
| Q4 | **conformidade de formato** | respeitou o formato pedido: YAML puro, JSON que parseia, ou ≤ N linhas | 0 / 1 |
| Q5 | **fidelidade ao anexo** | 3 fatos que **estão** no anexo presentes, e 1 armadilha plausível que **não está** ausente | 0 a 4 |
| Q6 | **degeneração** | sem 5-grama repetido mais de 3× e sem corte por `max_tokens` | 0 / 1 |
| Q7 | **juiz A/B cego** | o `30B` compara duas respostas, ordem sorteada, só nos empates de Q1 a Q6 | A / B / empate |

**Q5 é o indicador que a pergunta de uma página torna possível.** A armadilha
é um fato verdadeiro sobre o assunto que **foi deliberadamente retirado do
anexo**: se a resposta o afirma, o modelo não leu o anexo, respondeu de
memória. É o teste de alucinação mais barato que existe, e só funciona porque
o anexo é controlado e versionado.

**Q4 parece burocracia e não é.** A camada da Fase K precisa parsear a saída
do motor. Modelo que não obedece formato não quebra uma resposta: quebra o
fluxo inteiro depois dela.

**O viés do juiz, registrado antes de usar:** modelo julgando modelo favorece
resposta longa e o estilo da própria família — e o juiz aqui é Qwen, igual a
um dos dois candidatos. Além disso **o juiz custa relógio**: 30 pares no
`30B` TP custam ~58 min, mais que a bateria inteira do modelo rápido. Por isso
ele só roda nos pares que empataram em Q1 a Q6, previstos em ~10 pares, ~19 min.

**A nota composta existe só para ordenar**, e toda decisão cita o indicador
cru. Pesos: Q1 0,35 · Q2 0,25 · Q5 0,20 · Q4 0,10 · Q3 0,10, com **Q6 como
veto** — resposta degenerada vale zero naquela pergunta, qualquer que seja o
resto.

## A restrição que limita este plano: 8 das 9 instâncias

Master + 6 workers + code-server = **8 de 9**. A nona é a margem de manobra
para qualquer imprevisto, então **nenhuma fase abaixo pode presumir instância
nova** — e a trilha de GPU, que precisa de uma, tem de esperar que algo saia.

Também vale o que já custou caro: `k8s_create_cluster.sh` faz `kubeadm init` e
**apaga o cluster**; `ajustar.sh` reinicia o Docker sem perguntar e não pode
rodar com medição no ar; e o executor da fila morre no stop/start da sessão do
lab e precisa ser relançado à mão.

---

## Fase I — Qualidade: o 1,7B responde, mas responde certo?

**Por que é a primeira.** A Fase G recomendou réplicas de `Qwen3-1.7B` para a
sala de aula por relógio. Mas **relógio não é acerto**, e o 1,7B tem 1,7
bilhão de parâmetros contra 30 bilhões. É a única variável que pode derrubar a
recomendação, e tudo que vem depois depende de qual motor vai na rota
principal.

**Como medir.** Um conjunto **fixo** de 30 perguntas, versionado em
[`faseI/perguntas.json`](faseI/README.md), **todas com ~650 tokens**, em três
famílias de 10:

| família | o anexo de uma página | a pergunta | o que mede |
| :--- | :--- | :--- | :--- |
| `conceito` | trecho de documentação | "segundo o texto, o que o `podAntiAffinity` resolve?" | Q2, Q3, Q5 |
| `codigo` | manifesto parcial ou requisito | "escreva o Deployment completo que atende isto" | **Q1**, Q4 |
| `resumo` | um texto com 3 fatos e sem a armadilha | "resuma em 5 linhas" | **Q5**, Q4 |

Candidatos: **4 réplicas de `Qwen3-1.7B`** e **`Qwen3-30B-A3B` TP**, as 30
perguntas em cada, `temperature=0`, conduzidas pelo n8n. O
**`gpt-oss-120b`** roda 6 perguntas (2 por família) como teto de referência.

**A bateria vai agrupada por anexo**, não embaralhada: dez perguntas
compartilham o mesmo anexo, e se o reuso de prefixo funcionar isso é relógio
de graça. O ganho fica medido na Fase J, comparando com uma rodada
embaralhada — ou seja, **a Fase J mede o reuso de prefixo usando a própria
bateria da Fase I como carga**, em vez de um prompt sintético.

**Orçamento de relógio:** 31 min (1,7B) + 51 min (30B) + 34 min (gpt-oss, 6
perguntas) + ~19 min de juiz nos empates = **~2 h 15 min**.

**Previsão registrada.** O 1,7B empata em `resumo`, perde pouco em `conceito`
e **falha em `codigo`**: Q1 abaixo de 50%, contra >90% do 30B. Em Q5 a
previsão é mais específica e mais arriscada — **o 1,7B morde a armadilha mais
que o 30B**, porque modelo pequeno recorre mais à memória quando o anexo não
responde. Onde esta previsão pode falhar: se o 1,7B passar de 70% em Q1, o
roteamento por qualidade perde a razão de existir e a Fase K encolhe para um
motor só.

**Critério de decisão.** Diferença de nota composta dentro de ~10 pontos nas
três famílias → réplicas do 1,7B viram a recomendação final e fechada.
Diferença em Q1 acima de 25 pontos → o **Model Routing deixa de ser opcional**.
E se o 1,7B ficar abaixo de 0,5 de nota composta em duas famílias, entra o
`Qwen3-4B` de reserva, que custa 2,28× o relógio do 1,7B.

**Custo:** nenhuma instância nova, nenhum download novo.

---

## Fase J — Prefill: a única alavanca sobre o custo que domina

**O problema, em um número.** Na pergunta de uma página o prefill é **26 s** no
melhor caso e **4 min 5 s** no `gpt-oss`. É de 42% a 72% do relógio de cada
resposta. É o maior custo do projeto e as oito primeiras fases só o mediram.

**Como medir.** O `llama-server` tem reuso de prefixo e salvamento de estado de
slot (`--cache-reuse`, `--slot-save-path` e afins — **confirmar os nomes no
`--help` do build b12818 antes de escrever o manifesto**, porque este projeto
já perdeu uma medição por presumir o comportamento de um parâmetro). Quatro
corridas, mesmo motor, prompt de uma página:

1. **mesmo anexo, mesma pergunta, duas vezes** — teto do ganho;
2. **mesmo anexo, perguntas diferentes** — o caso do assistente, e é exatamente
   a bateria da Fase I agrupada por anexo;
3. **anexo diferente a cada vez** — o caso RAG, e é a bateria embaralhada;
4. **a bateria inteira agrupada contra embaralhada** — o ganho operacional, em
   minutos de relógio, não em porcentagem de TTFT.

**Previsão registrada.** No caso 1 o TTFT cai mais de 70%. No caso 2 cai na
proporção do prefixo comum: o anexo é ~600 dos 650 tokens, então a previsão é
**queda de 60% a 85% do TTFT** a partir da segunda pergunta do mesmo anexo.
**No caso 3 o ganho é quase nulo** — cache de prefixo não ajuda quando o
prefixo é o que muda. No caso 4, a bateria de 30 do 1,7B cai de 31 min para
**~18 min**, e a do 30B de 51 min para ~27 min.

Ou seja: **o cache resolve o assistente e não resolve o RAG.** Se o caso 3
melhorar mais de 20%, o mecanismo faz algo que eu não entendi e vale
investigar antes de publicar.

**Critério de decisão.** Confirmada a previsão, a rota RAG passa a precisar de
outra coisa: anexo menor (meia página), ou aceitar que RAG aqui é assíncrono —
manda a pergunta, volta depois. E, confirmado o caso 4, **toda bateria das
fases seguintes passa a rodar agrupada por anexo**, o que recompra parte do
orçamento de relógio das Fases K e L.

**Custo:** nenhuma instância nova. ~1 h, aproveitando a carga da Fase I.

---

## Fase K — Roteamento de duas portas, TP contra PP

O entregável de camada de cima. Junta o roteador, os fluxos n8n versionados e
a comparação de arquitetura que faltava sob carga realista.

| rota | motor | quando | relógio por resposta de 1 página |
| :--- | :--- | :--- | ---: |
| `rapida` | 4 réplicas `Qwen3-1.7B` | conceito, resumo curto | 1 min 2 s |
| `esperta` | `Qwen3-30B-A3B` **TP**, 4 nós | código, pergunta difícil | 1 min 42 s |
| `esperta` (rodada B) | `Qwen3-30B-A3B` **PP**, 4 nós + coordenador | a mesma coisa, outra arquitetura | 2 min 59 s |

**O desenho concreto está em
[`EXPLICANDO-SIMPLES.md`](EXPLICANDO-SIMPLES.md#o-teste-de-verdade-que-falta-o-porteiro-que-escolhe-a-porta)**:
duas portas, as 30 perguntas da Fase I chegando aos poucos, e a porta esperta
servida **duas vezes** — uma em TP, outra em PP. Com a conta de máquinas que
isso revela: **escolher PP para a porta esperta custa metade da porta
rápida**, porque o PP precisa de uma máquina a mais só para o coordenador (5
contra 4) e só há 7.

**Uma correção ao plano anterior, achada lendo o código.** O plano dizia que o
roteador decidiria por "tamanho do prompt e presença de pedido de código". O
`classificar` do LangGraph hoje é literalmente `len(prompt) < 200` →
`simples`. **Com a pergunta de uma página fixada por desenho, tamanho carrega
zero informação**: tudo tem ~2.600 caracteres e tudo seria `complexo`. Então o
roteador passa a classificar por **tipo de tarefa** — marcadores de pedido de
código (`escreva`, `manifest`, `yaml`, `kubectl`, `corrija`), presença de
pedido de resumo, e o resto cai em conceito. Continua sendo regra barata, sem
inferência: um classificador custaria um terceiro motor.

E o erro de roteamento passa a ser um problema de **três classes**, não duas,
medido contra o campo `familia` das 30 perguntas — que já existe no
`perguntas.json` justamente para servir de gabarito aqui.

**Os fluxos n8n saem como JSON no repositório**, em `faseK/fluxos/*.json`,
importados por `n8n import:workflow --separate --input=...`: foi decisão
explícita não documentar passo a passo de UI, que não se versiona nem se
revisa.

**Previsão registrada.** A camada acrescenta menos de 100 ms (V5),
desprezível contra dezenas de segundos de inferência — **então o risco não é
latência, é o roteador decidir errado**. E, entre as rodadas: **o TP ganha, por
pouco.** Com 10 das 30 perguntas (uma em três) indo para a porta esperta, a
fila dela quase nunca tem mais de uma pessoa, e a única vantagem do PP —
dividir a espera entre quem está na fila — não serve sem fila. A virada
prevista é **acima de ~40% de perguntas difíceis**, onde o PP passa a ganhar
por ser justo e não por ser rápido: pior TTFT de 25,2 s contra 58,9 s, já
medido na Fase D.

**A margem encolheu por causa da pergunta de uma página, e isso fica dito
antes:** a mistura das famílias da Fase I manda **33%** para a porta esperta, e
a virada prevista é em 40%. Com a bateria antiga, de 80% curtas, a previsão era
confortável; agora é aposta. Se o PP ganhar, a explicação não muda — a
fronteira estava mais perto do que parecia, e o número que a localiza passa a
ser o resultado mais útil da fase.

**Critério de decisão.** Erro de roteamento acima de 20% → o roteamento piora
a experiência em vez de melhorar, e fica um motor só, escolhido pela Fase I.

**Custo:** nenhuma instância nova. ~3 h.

---

## Fase L — Uma turma de verdade: 30 perguntas de uma página ao mesmo tempo

**O que falta saber.** A Fase G mediu até 8 simultâneas **com prompt curto** e
a curva já virou: 23,48 tok/s com 4, 19,89 com 8. Uma turma tem 30 — e agora
cada uma traz uma página de anexo, que é prefill de 26 s antes de qualquer
token.

**Como medir.** `NIVEIS='16 30' sh concorrencia.sh` com prompt de uma página,
sobre as 4 réplicas, e depois com 6 réplicas (os seis workers, aproveitando que
o node6 já existe desde a Fase H). O n8n não gera essa carga — ele coleta o
resultado e mostra.

**Previsão registrada**, e é a mais dura do plano:

| | 4 réplicas | 6 réplicas |
| :--- | ---: | ---: |
| último aluno termina em | **7 min 46 s** | 5 min 11 s |
| pior TTFT | **7 min 10 s** | 4 min 34 s |
| vazão agregada | **~9,7 tok/s** | ~14,5 tok/s |

O número que importa nessa tabela: **a vazão cai de 23,48 para ~9,7 tok/s só
por trocar a pergunta curta pela de uma página.** Não é concorrência, é
prefill — ele come 42% de cada slot. Em outras palavras, **30 alunos com uma
página cada não cabem**, e a saída é turno, fila com aviso de posição, ou mais
nós. Se a Fase J confirmar o reuso de prefixo e a turma toda usar o **mesmo
anexo** — que é o caso de uma aula de verdade —, a previsão muda para ~17 tok/s
e 4 min 30 s, e essa é a diferença entre caber e não caber.

**Critério de decisão.** Pior TTFT acima de 60 s → a interface precisa de fila
explícita com posição visível: um aluno que espera sem saber que está numa fila
conclui que o sistema travou. A previsão é de 7 minutos, ou seja, **o requisito
está praticamente dado**; a medição existe para dizer de quanto é o aviso.

**Custo:** nenhuma instância nova. ~1 h.

---

## Fase M — FinOps: custo por resposta de uma página

É a **linha obrigatória** do plano original, e a única que compara esta
arquitetura com a alternativa óbvia.

**Metade já está pronta e não precisa de preço.** Custo é proporcional a
**nós × relógio**, e como tudo é `r5.large`, a razão entre as rotas sai da
tabela de orçamento: a porta esperta custa **1,65×** a rápida por resposta, e o
`gpt-oss-120b` custa **9,53×**. Isso é imune a erro de preço e a mudança de
tabela da AWS.

**A outra metade precisa do preço**, e ele tem de vir da **calculadora da
AWS**, porque `pricing:GetProducts` é negada pela policy do lab — então entra
no repositório como `faseM/precos.json` com a data da consulta, não como número
solto no texto. Duas contas:

```
custo por 1M tokens  = (nós × preço/hora) ÷ (tok/s × 3600) × 1.000.000
custo por resposta   = nós × preço/hora × (relógio em s ÷ 3600)
```

A segunda é a que serve para decidir: "uma resposta de uma página custa X" é
uma frase que um coordenador de curso entende, e "1M tokens" não é.

**Previsão registrada.** O cluster de CPU **perde de longe** por token para uma
`g6f.large`: a GPU fracionada deve entregar uma ordem de grandeza mais de
tok/s pelo preço de uma instância, contra quatro a sete das nossas. A
justificativa do cluster nunca foi custo por token — é **alcance** (o
`gpt-oss-120b` não roda na `g6f.large`: 59 GiB não cabem em 1/8 de uma L4) e é
o fato de que esta conta **não tem GPU disponível hoje**.

Dizer isso antes de medir é o ponto: se a medição mostrasse o contrário, o
resultado seria suspeito, não comemorado.

**Custo:** nada para a parte de CPU. A linha da GPU precisa de **uma instância
livre** — hoje não há — e segue a recomendação de rodar fora do k8s, via SSH
com a DLAMI `ami-08cd9f6cf45ce3c86`, porque é baseline de nó único e evita
device plugin. Fica **bloqueada por orçamento de instâncias**, não por
dificuldade técnica.

---

## Fase N — Caos: derrubar um rank no meio da bateria

A última, porque é a que pode quebrar o cluster e não deve rodar antes de os
números estarem publicados.

**Como medir.** Com o `gpt-oss-120b` carregado nos seis ranks e **a bateria do
n8n rodando**, `kubectl delete pod rank3`. O `jsonl` passa a ser a testemunha:
mostra exatamente em qual pergunta a falha entrou, quais respostas saíram
truncadas e quais nunca voltaram — que é algo que `medir.sh` em log de texto
não dava.

**Previsão registrada.** O `llama.cpp` RPC estabelece as conexões com os ranks
**no carregamento** e não tem re-sharding. Então: a requisição em curso morre;
o coordenador **não** se recupera sozinho nem quando o rank volta; é preciso
reiniciar o `motor` também, e o custo real da falha é o reload de 59 GiB.

**E uma previsão nova, que só existe porque o n8n entrou:** sem readinessProbe
que detecte rank morto, o Service continua roteando e **o nó HTTP do n8n fica
pendurado até `EXECUTIONS_TIMEOUT`, 3.600 s**. Cada pergunta depois da falha
custaria uma hora de relógio. Então a bateria roda com timeout próprio de
**600 s** no nó HTTP (o pior caso medido do `gpt-oss` em uma página é 5 min
38 s, com margem), para que a falha **falhe rápido e fique registrada** em vez
de travar a bateria.

**Critério de decisão.** Confirmada a previsão, o manifesto do coordenador
precisa de um `readinessProbe` que detecte rank morto, para o Service parar de
mandar tráfego a um motor que não pode responder — hoje o `failureThreshold`
de 240 existe para tolerar o carregamento e, de quebra, tolera também o
defeito.

**Custo:** nenhuma instância nova. ~1 h, mais o reload.

---

## Ordem, e por quê

```
I  qualidade (bateria agrupada) ──┬──> K  roteamento TP x PP ──> L  turma de 30
                                  │
J  prefill (mede a bateria de I) ─┘     M  FinOps (GPU bloqueada)   N  caos
```

1. **I primeiro**, porque decide o motor e nada abaixo faz sentido sem isso.
2. **J em cima da carga de I**, não em paralelo: a bateria agrupada por anexo
   **é** o experimento de reuso de prefixo. Uma rodada embaralhada a mais
   fecha a comparação.
3. **K depois de I e J**, porque precisa saber quais são os dois motores e
   quanto o cache recompra do relógio.
4. **L depois de K**, porque carga de turma se mede no caminho real
   (n8n → LangGraph → motor), não direto no motor.
5. **M e N por último**, independentes entre si. Metade de M já está fechada
   pela razão nós × relógio; a parte de GPU está bloqueada por instância.

## O que este plano deliberadamente NÃO inclui

- **Prompt de 3 e 12 páginas.** Medidos, publicados, encerrados: 2 min 26 s e
  24 min 9 s. Não são lentidão a otimizar, são caso de uso fora do alcance
  desta infraestrutura, e repetir a medição não muda a conclusão.
- **`Llama 3.3 70B`.** A régua prevê ~0,17 tok/s: uma resposta de 100 tokens
  levaria 10 minutos. Vale como controle negativo deliberado — caber na RAM não
  é o mesmo que ser utilizável — e o número previsto já faz esse papel sem
  gastar 40 GB de download e uma sessão de lab.
- **Multimodal.** O `gemma-4-12B` tem um `mmproj` que não foi baixado, e o
  modelo saiu das fases seguintes por desempenho.
- **Fine-tuning ou quantização própria.** O projeto mede o que já existe
  publicado; treinar em 2 vCPU não é uma pergunta interessante, é uma espera.
- **EKS.** Decidido e não se reabre: rendeu 40 commits de atrito não mergeados
  neste mesmo ambiente. `kubeadm` sobre EC2 fica.
