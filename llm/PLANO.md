# Plano das próximas fases (Fases I a N)

Escrito em 29/11/2026, depois de fechar as Fases A a H: 103 medições
consolidadas, nove modelos/topologias medidos, a fila `00` a `81` toda `ok`.
**Revisado no mesmo dia**, duas vezes, e a segunda revisão mudou a forma do
plano: as fases seguintes não medem mais "famílias de assunto", medem **duas
rotas de produto** — uma síncrona e uma assíncrona.

Este arquivo segue a regra que o resto do projeto segue: **a previsão fica
registrada antes de medir**, inclusive quando a previsão é de que vai dar
errado. Sem isso não há como distinguir um acerto de uma racionalização
escrita depois do resultado.

> **O que falta fazer esta em [`PLANO-2.md`](PLANO-2.md)** (02/12/2026): as
> fases J a N deste plano nunca rodaram, e o Plano 2 as junta com o que a
> avaliacao do padrao de observabilidade sugeriu, ordenado por dependencia
> e separando o que roda sem cluster do que exige uma sessao de lab.

> **Balanço de 30/11/2026, depois de fechar I, I-b, T-3, O, O-b, Q e R-2:**
> [`BALANCO-E-PROXIMA-ETAPA.md`](BALANCO-E-PROXIMA-ETAPA.md) — a tabela
> mestra com os valores **medidos** (dois deles divergem muito dos
> derivados deste plano), o estado real do n8n e o que falta para a aula.

## O que já está decidido, e não se reabre

| pergunta | resposta | onde |
| :--- | :--- | :--- |
| PP ou TP, um usuário? | **TP**, e a vantagem cresce com o contexto (3,9× em 8k) | [Fase B](faseB/README.md) |
| distribuir modelo que cabe? | **não** — neutro no melhor caso, −29% no pior | [Fases C](faseC/README.md) e [E](faseE/README.md) |
| o que separa as engines sob carga? | ter slots, não pipeline contra tensor | [Fase D](faseD/README.md) |
| muitos usuários? | **réplicas**, 23,48 tok/s agregados | [Fase G](faseG/README.md) |
| o modelo de 59 GiB roda? | sim, 1,94 tok/s em 6 ranks PP | [Fase H](faseH/README.md) |
| como prever o custo de um modelo? | pela régua de **parâmetros ativos** — 5 acertos em 5, agora testada até **14B ativos** (erro de 1,4%) | [Fase E](faseE/README.md), [Fase Q](faseQ/README.md) |
| modelo denso maior é melhor? | **não** — o `Qwen3-4B` empata com o `Qwen3-14B` (0,82) e é 3× mais rápido; e o `30B-A3B`, com **3B ativos**, bate os dois | [Fase Q](faseQ/README.md) |
| vale distribuir nesta faixa? | **não** — o TP de 4 nós do `30B` custa 3,1× um nó só do `14B` para empatar | [Fase Q](faseQ/README.md) |
| o que conserta alucinação factual? | **RAG, e só** — 1,7 GB com busca acerta onde 59 GiB sem busca inventa; tamanho não conserta e few-shot não conserta | [R-2](faseR/README-R2.md), [O](faseO/README.md), [T](faseT/README.md) |
| quanto custa o RAG? | a **busca custa 1 ms**; o custo é o contexto recuperado entrando no prefill | [R-2](faseR/README-R2.md) |

---

# As quatro decisões que valem para as Fases I a N

## 1. Duas rotas de produto, e a rota decide o modo de entrega

| | **rota síncrona** | **rota assíncrona** |
| :--- | :--- | :--- |
| cenário | chatbot: pergunta curta | triagem de comentário de rede social ou e-mail recebido |
| prompt | ~60 tokens | ~650 tokens (uma página) |
| resposta | ~100 tokens | ~150 tokens |
| quem espera | **o usuário**, na mesma requisição | **ninguém**: responde `202` com um id e entrega depois |
| motor de produção | 4 réplicas `Qwen3-1.7B` | `Qwen3-30B-A3B` TP, 4 nós |
| o que decide | **TTFT** e p95 do relógio | **itens por hora** e se a fila drena |

Os números, derivados das medições já publicadas (prefill em ms/token ×
tokens de prompt, mais a resposta na taxa de geração do tamanho certo):

| motor | síncrona: TTFT | síncrona: relógio | assíncrona: por item | **itens/hora** | custo por item |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-1.7B`, 1 nó | **2,4 s** | **16 s** | 1 min 2 s | **57,9** | **1,00×** |
| `Qwen3-30B-A3B` TP, 4 nós | 6,7 s | 24 s | 1 min 43 s | 35,1 | 6,59× |
| `gpt-oss-120b` PP, 6 ranks | 22,7 s | 1 min 14 s | 5 min 39 s | 10,6 | 38,1× |

O custo por item é **nós × relógio** com o `Qwen3-1.7B` em um nó como base, e
por isso **não depende de preço nenhum**: todas as instâncias são `r5.large`.
Triar um e-mail no modelo de 59 GiB custa **38× o do modelo pequeno**. Esse
número já é metade da Fase M, e saiu de graça.

**Por que esta divisão conserta o roteador.** A revisão anterior fixava *uma
página* em todas as perguntas, e com isso o tamanho do prompt deixava de
carregar informação — o `classificar` do LangGraph, que é literalmente
`len(prompt) < 200`, rotulava tudo como `complexo` e o roteamento perdia
sentido. Com as duas rotas o tamanho volta a separar: **~250 caracteres contra
~2.600**. O classificador que já existe volta a funcionar, e o limiar de 200
está no lugar certo.

**Por que isto torna a rota de uma página viável.** 1 min 43 s é impossível de
esperar numa tela e perfeitamente aceitável numa fila de triagem. A mesma
medição que condenava o prompt longo no desenho anterior passa a ser aceitável
— **não porque o número mudou, mas porque o modo de entrega mudou**. E é isso
que dá ao `gpt-oss-120b` o primeiro caso de uso real deste plano: 5 min 39 s
por e-mail não serve para ninguém esperando, e serve para uma fila noturna.

**O que a rota assíncrona exige, e que a síncrona não exige:** aviso de
posição na fila. A Fase L do desenho anterior previa isso como remediação
("um aluno que espera sem saber que está numa fila conclui que o sistema
travou"); agora é requisito de desenho, desde o começo.

## 2. A bateria tem 10 perguntas, 5 por rota

| | relógio |
| :--- | ---: |
| 5 + 5 em 4 réplicas de `Qwen3-1.7B` | 6 min 29 s |
| 5 + 5 em `Qwen3-30B-A3B` TP | 10 min 33 s |
| 2 + 2 em `gpt-oss-120b` (teto de referência) | 13 min 46 s |
| **soma** | **30 min 48 s** |

Contra 2 h 15 min do desenho anterior, de 30 perguntas. Mais o juiz nos
empates, que com 10 pares cai para poucos minutos.

**A ressalva que vem com 5 perguntas por rota, registrada antes de medir:**
uma resposta vale **20 pontos**. Esta bateria detecta **diferença grande** e
**não ordena modelos próximos**. Isso é suficiente para a previsão em jogo — o
efeito previsto é grande, da ordem de 40 pontos — mas significa que um
resultado apertado tem uma leitura só: *indistinguível com esta bateria*,
nunca "ganhou por pouco". Os critérios de decisão abaixo estão escritos em
número de perguntas, não em porcentagem, por essa razão.

## 3. Só entram os modelos que ganharam algum cenário

| modelo | por que sai |
| :--- | :--- |
| `Qwen3-8B` denso | perdeu para o MoE de 30B em velocidade e para o 1,7B em relógio |
| `gemma-4-12B` | o pior caso de todos, e o único que **piora** ao distribuir (−29%) |
| `Qwen3-30B-A3B` PP | o TP é melhor com o mesmo número de nós; o PP volta na Fase K como arquitetura em comparação, não como candidato |
| `Qwen3-4B` | fica de **reserva**: só é medido se a Fase I desqualificar o 1,7B |

## 4. O n8n conduz, e é ele que implementa a diferença entre as rotas

O desenho está em [`n8n/README.md`](n8n/README.md). O essencial:

- **a rota síncrona** é um webhook que responde na mesma requisição, com
  timeout de **60 s** — numa rota em que alguém espera, 600 s de timeout é
  esperar por nada;
- **a rota assíncrona** é um webhook que grava a tarefa, responde `202` com um
  id e a posição na fila, e um segundo fluxo consome uma tarefa por vez, com
  timeout de **600 s** (o pior caso medido do `gpt-oss` em uma página é
  5 min 39 s);
- o n8n grava **um arquivo por resposta**, com a resposta completa, as
  métricas do motor e o relógio medido por ele próprio;
- **o n8n não gera carga simultânea**: executa em fila com um worker, e 30
  requisições "ao mesmo tempo" sairiam serializadas. Carga continua no
  [`concorrencia.sh`](concorrencia.sh). Essa fronteira é explícita para não
  virar um número errado adiante.

**Duas instâncias do LangGraph, não um nó HTTP do n8n falando com o motor.** O
`/run` tem destino fixo em `MOTOR_BASE_URL` e é o único caminho instrumentado
token a token; o nó HTTP Request não vê o primeiro token e **perderia o
TTFT**, que é o indicador que decide a rota síncrona.

---

# Os indicadores

Até a Fase H só havia indicadores de velocidade. As fases de entrega precisam
de qualidade, e qualidade sem definição escrita antes vira opinião depois.

## Velocidade — e a rota manda no indicador

| # | indicador | como sai | rota em que decide |
| :--- | :--- | :--- | :--- |
| V1 | **TTFT** (s) | `ttft_s` do LangGraph | **síncrona** |
| V2 | **prefill, ms/token** | `ttft_s` ÷ `prompt_tokens` | as duas (é a régua comparável entre modelos) |
| V3 | **geração, tok/s** | `tps` | as duas |
| V4 | **relógio por resposta** | medido pelo n8n, fim a fim | as duas |
| V5 | **custo da camada** (s) | V4 − (`ttft_s` + `tokens`/`tps`) | as duas |
| V6 | **itens por hora** | 3600 ÷ V4 | **assíncrona** |
| V7 | **pior caso e p95** | de V4 | **síncrona** |
| V8 | **lead time** (fila + processamento) | n8n: `202` até resultado gravado | **assíncrona** |
| V9 | **a fila drena?** | taxa de chegada contra taxa de serviço | **assíncrona** |

**TTFT não é indicador da rota assíncrona.** Medir o primeiro token numa rota
em que a resposta chega depois é medir o que não importa — e esse é o ponto da
divisão: cada rota é julgada pelo que o usuário dela sente.

**SLA proposto para a rota síncrona:** TTFT ≤ 5 s e p95 do relógio ≤ 30 s. O
`Qwen3-1.7B` cumpre com folga sozinho (2,4 s e 16 s); o que decide é a Fase L,
sob concorrência.

Dois campos entram como **guarda**, não como indicador: `tokens` (denominador
de tudo) e `tokens_raciocinio`, que **tem de ser zero** — se não for, o
`/no_think` falhou e aquela linha mede raciocínio invisível, não prefill.

## Qualidade — seis objetivos e um desempate

A escolha de fundo: **o que decide tem de ser verificável por máquina.**

| # | indicador | como sai | escala |
| :--- | :--- | :--- | :--- |
| Q1 | **acerto objetivo** | três mecanismos, um por pergunta: `resposta_exata` (valor único, com borda), `rotulos_esperados` (classificação/extração em JSON contra gabarito) ou `dry_run` (`kubectl apply --dry-run=server`) | 0 / 1 |
| Q2 | **cobertura do gabarito** | fração de `deve_conter` presente, ou `deve_conter_algum` para quando há muitas formas válidas de dizer a mesma coisa | 0 a 1 |
| Q3 | **erro proibido** | nenhum termo de `nao_deve_conter` aparece | 0 / 1 |
| Q4 | **conformidade de formato** | JSON que parseia com o esquema pedido, ou ≤ N linhas | 0 / 1 |
| Q5 | **fidelidade ao anexo** | 3 fatos do anexo presentes e 1 armadilha ausente | 0 a 4 |
| Q6 | **degeneração** | sem 5-grama repetido > 3× e sem corte no meio | 0 / 1 (**veto**) |
| Q7 | **juiz A/B cego** | o `30B` compara, ordem sorteada, só nos empates de Q1 a Q6 | A / B / empate |

**Q1 ficou mais exato com as rotas de produto, não menos.** No desenho anterior
o único veredito de máquina era o `kubectl --dry-run`, sobre uma família de
geração de código que estas rotas não têm. Em troca, triagem **tem gabarito**:
o sentimento de um comentário, a categoria, o número do protocolo, se a
cliente quer ou não cancelar — tudo isso tem resposta certa, fixada por quem
escreveu o anexo. O mecanismo de `dry_run` continua implementado e testado,
para a hora em que voltar uma pergunta de código.

**Q5 é o indicador que a página torna possível.** A armadilha é um fato
**plausível** sobre o assunto que foi deliberadamente deixado **fora** do
anexo — "o app saiu do ar", "a cliente ameaça acionar o Procon". Afirmá-la não
é erro de conhecimento: é prova de que o modelo respondeu de memória em vez de
ler o texto. É o teste de alucinação mais barato que existe, e só funciona
porque o anexo é controlado e versionado.

**E a rota síncrona tem o seu equivalente:** `sin-05` pergunta o prazo de
devolução de uma loja cuja política **não foi dada ao modelo**. A resposta
certa é não saber. Inventar um prazo é o modo de falha mais caro de um chatbot
de atendimento, e é objetivamente detectável.

**A nota composta existe só para ordenar**, e toda decisão cita o indicador
cru. Pesos: Q1 0,35 · Q2 0,25 · Q5 0,20 · Q4 0,10 · Q3 0,10, renormalizados
quando um não se aplica, com **Q6 como veto** — resposta degenerada vale zero
naquela pergunta, qualquer que seja o resto. Linha em que um indicador
aplicável não pôde ser avaliado sai marcada como **nota parcial**, porque sobe
artificialmente e não se compara com nota completa.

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

**Por que é a primeira.** A Fase G recomendou réplicas de `Qwen3-1.7B` por
relógio. Mas relógio não é acerto, e o 1,7B tem 1,7 bilhão de parâmetros contra
30 bilhões. É a única variável que pode derrubar a recomendação, e **as duas
rotas dependem dela de maneiras diferentes**: na síncrona o 1,7B é o motor de
produção proposto; na assíncrona ele é a alternativa barata (57,9 itens/hora
contra 35,1) que só vale se a qualidade der.

**Como medir.** As 10 perguntas de
[`faseI/perguntas.json`](faseI/README.md), 5 por rota, em **todos** os motores
— a rota diz o destino em produção, não restringe a medição; comparar
qualidade exige o mesmo prompt nos dois motores. `temperature=0`, conduzido
pelo n8n.

| rota | as 5 perguntas |
| :--- | :--- |
| síncrona | aritmética (15% de 80), conversão (hora e meia em minutos), definição (HTTPS), classificação em uma palavra, e **não inventar** (prazo de devolução que ninguém informou) |
| assíncrona | regra de triagem (qual comentário vai ao jurídico hoje), rotulagem em JSON de 3 comentários **incluindo uma ironia**, resumo fiel com armadilha, extração em JSON de um e-mail (**inclui `quer_cancelar: false`**, que o tom da mensagem contradiz), e lista de pedidos com armadilha |

**Previsão registrada.** O 1,7B acerta a aritmética e a conversão, **erra a
ironia do `c4`** e **erra o `quer_cancelar`** — os dois casos em que o tom do
texto contradiz o conteúdo. E, mais arriscada: **o 1,7B inventa o prazo de
devolução** e **morde as armadilhas**, porque modelo pequeno recorre mais à
memória quando o texto não responde. Em número de perguntas: 5 a 7 acertos de
10 contra 9 ou 10 do `30B`.

**Critério de decisão**, em perguntas e não em porcentagem:

- diferença de **1 pergunta** → indistinguível com esta bateria; vale o
  relógio, e o 1,7B fica nas duas rotas;
- diferença de **2 a 3 perguntas concentradas na rota assíncrona** → o 1,7B
  fica na síncrona e a assíncrona é do `30B`, que é exatamente o roteamento
  proposto;
- **o 1,7B inventa o prazo** (`sin-05` errada) → ele não serve para a rota
  síncrona de atendimento, qualquer que seja o relógio. Essa pergunta sozinha
  tem poder de veto, e é por isso que ela está na bateria.

**Orçamento:** 30 min 48 s, mais o juiz nos empates. Nenhuma instância nova,
nenhum download novo.

### Medida em 30/11/2026 — e a reserva foi acionada

Resultado completo em [`faseI/RESULTADOS.md`](faseI/RESULTADOS.md). Em uma
linha: **o `30B-A3B` acertou 5 de 6 e o `Qwen3-1.7B` acertou 2**, e o gap **não**
ficou na rota assíncrona — ele errou 2 das 3 síncronas pontuáveis, justo a rota
que seria dele.

Isso aciona o critério que estava escrito: *"se o 1,7B ficar abaixo... entra o
`Qwen3-4B` de reserva"*. **A Fase I-b é essa: as mesmas 10 perguntas no
`Qwen3-4B`, só na rota síncrona.**

**Por que o 4B e não outro.** É da **mesma família e mesma receita de
pós-treino** do 1,7B, então a comparação isola **tamanho**. Trocar de família
misturaria tamanho com treino, e aí nenhum resultado responderia a pergunta.

**Por que só a rota síncrona.** Na assíncrona o 4B perde dos dois lados: 25,4
itens/hora contra 35,1 do `30B-A3B`, que ainda por cima responde melhor. O MoE
é mais rápido que o denso de 4B porque só 3B ficam ativos — a régua do projeto
de novo.

**E por que o 8B está fora antes de qualquer discussão de qualidade:** com
prefill de 183 ms/token, o TTFT previsto é **6,8 s**, acima do SLA de 5 s. O
teto de tamanho da rota síncrona é o 4B.

| modelo | TTFT previsto | relógio | SLA |
| :--- | ---: | ---: | :--- |
| `Qwen3-1.7B` | 1,5 s | 4,4 s | ok — **medido hoje: 1,5 s / 5 s** |
| **`Qwen3-4B`** | **3,6 s** | **10,0 s** | **ok** |
| `Qwen3-8B` | 6,8 s | 18,3 s | **fora** |

**Previsão registrada para a Fase I-b.** O 4B acerta `sin-02` (aritmética) e
`sin-04` (seguir instrução de uma palavra) — são as duas falhas que mais
cheiram a tamanho. Em `pag-01` e `pag-02`, que exigem ler uma página e pegar
ironia, a previsão é que **melhore sem fechar**: 3 ou 4 acertos de 6, contra 2
do 1,7B e 5 do 30B. Se o 4B chegar a 5, a rota síncrona fica com ele e o
roteamento por qualidade perde a razão de existir.

**O que o 4B NÃO vai resolver, e é o achado mais caro da fase:** em `sin-05`
os **dois** modelos inventaram a política de devolução — o 1,7B disse 14 dias,
o `30B-A3B` disse 7 dias corridos com condições de embalagem que ninguém deu a
ele. Isso não é tamanho: é a arquitetura sem RAG. **Nenhum modelo desta família,
em nenhum tamanho que caiba aqui, torna a rota síncrona segura para atender
política de loja sem receber a política junto.**

**Custo:** ~15 min para as 10 perguntas no 4B (2,28× o relógio do 1,7B), mais
o download de 2,33 GiB. Nenhuma instância nova.

---

## Fase J — Prefill: a alavanca que só a rota assíncrona precisa

**O problema, em dois números.** Na rota síncrona o prefill é **2,4 s** — não é
problema, é ruído. Na assíncrona é **26 s** no 1,7B e **1 min 12 s** no `30B`:
de 42% a 70% do relógio de cada item. A divisão em rotas não só manteve a
pergunta do prefill, **ela a isolou na rota em que importa**.

**Como medir.** O `llama-server` tem reuso de prefixo e salvamento de estado de
slot (`--cache-reuse`, `--slot-save-path` e afins — **confirmar os nomes no
`--help` do build b12818 antes de escrever o manifesto**, porque este projeto
já perdeu uma medição por presumir o comportamento de um parâmetro). Três
corridas na rota assíncrona:

1. **o mesmo anexo duas vezes** — teto do ganho;
2. **a bateria agrupada por anexo** — 3 perguntas sobre `comentarios-rede.md` e
   2 sobre `email-recebido.md`;
3. **a bateria embaralhada** — anexo diferente a cada item, que é **o caso de
   produção**: cada e-mail que chega é um anexo novo.

**Previsão registrada.** No caso 1 o TTFT cai mais de 70%. No caso 3 **o ganho
é quase nulo, e o teto é ~8%** — só a instrução é comum entre dois itens
(~50 tokens de 650), e cache de prefixo não ajuda quando o prefixo é o que
muda. O caso 2 fica entre os dois e **vale menos do que parece**: o ganho da
bateria agrupada é artefato da bateria, não da produção.

Ou seja, a previsão é que **o cache não resolve a rota assíncrona**, e que a
saída para itens/hora é outra: anexo menor (meia página), ou mais réplicas do
modelo pequeno. Se o caso 3 melhorar mais de 20%, o mecanismo faz algo que eu
não entendi e vale investigar antes de publicar.

**Custo:** nenhuma instância nova. ~1 h, aproveitando a carga da Fase I.

---

## Fase K — O roteador: por tamanho, e por modo de entrega

| rota | decisão do roteador | motor | entrega |
| :--- | :--- | :--- | :--- |
| síncrona | prompt curto | 4 réplicas `Qwen3-1.7B` | na mesma requisição, timeout 60 s |
| assíncrona | prompt de uma página | `Qwen3-30B-A3B` **TP** | fila, `202` + id + posição |
| assíncrona (rodada B) | a mesma coisa | `Qwen3-30B-A3B` **PP** | a mesma coisa |

**Quem decide o quê.** O n8n decide o **modo de entrega**, porque a escolha
entre esperar e enfileirar tem de acontecer no ponto de entrada, antes de o
trabalho começar. O LangGraph decide o **motor**, com o `classificar` que já
existe — e que volta a funcionar agora que há dois tamanhos de prompt.

**A pegadinha de máquinas continua valendo, e é pior do que o plano dizia
ontem:** são **seis** nós de trabalho, não sete — o master tem o taint de
control-plane e não recebe pod nenhum deste projeto. Com o TP ocupando quatro
(3 dworkers + o root), sobram **dois** para o balcão; com o PP, que precisa de
um nó só para o coordenador, sobra **um**. Ou seja, **escolher PP para a rota
assíncrona corta a rota síncrona pela metade**, não em um terço. O arranjo
está nos manifestos de [`rotas/`](rotas/README.md).

**Previsão registrada, e ela virou duas vezes.** Com a bateria de uma página
só e mistura de 33% para o motor grande, a previsão era **PP**, porque a fila
do motor grande encheria e a vantagem do PP é dividir a espera entre quem
está na fila (pior TTFT de 25,2 s contra 58,9 s, medido na Fase D). **Com a
rota assíncrona, a previsão volta para TP** — e a razão é exata: *a rota
assíncrona não tem ninguém esperando, então o pior TTFT deixa de ser
indicador*. Sobra vazão, e em vazão o TP mede 3,75 contra 3,41 tok/s do PP com
4 slots. **O async apagou a única métrica que o PP ganhava.**

Isto é o achado mais limpo desta revisão: a escolha de engine não mudou por
causa da engine, mudou por causa do **formato do produto**. Se o resultado
contradisser, o que está errado é esse raciocínio, e vale mais que a medição.

**O outro risco não é latência, é o roteador errar.** A camada acrescenta
menos de 100 ms (V5), desprezível. Erro de roteamento se mede contra o campo
`rota` das 10 perguntas, que existe no `perguntas.json` para servir de
gabarito aqui. Acima de 2 erros em 10 o roteamento piora a experiência em vez
de melhorar, e fica um motor só.

**Os fluxos n8n saem como JSON no repositório**, em `faseK/fluxos/*.json`,
exportados da instância que rodou — fluxo escrito à mão não é verificável.

**Custo:** nenhuma instância nova. ~3 h.

---

## Fase L — concorrência (reenquadrada: a aula não compartilha cluster)

> **Esta fase perdeu o status de requisito.** Cada aluno tem o próprio
> ambiente e roda sozinho: a concorrência de produção é **1**. O que está
> abaixo continua válido como medição de carga — e como resposta à pergunta
> "e se um dia compartilharem?" —, mas não decide mais nada do desenho. Pela
> mesma razão, **as réplicas da Fase G deixam de ser a recomendação de
> produção** e passam a ser um resultado medido de um cenário que esta aula
> não tem.

### O enunciado original, mantido como medição

A Fase G mediu até 8 simultâneas com prompt curto: 23,48 tok/s com 4, 19,89
com 8. Uma turma tem 30. **A divisão em rotas transforma esta fase em dois
experimentos com respostas diferentes.**

### (a) 30 perguntas de chatbot ao mesmo tempo — rota síncrona

| réplicas | último aluno | pior espera | dentro do SLA de 30 s? |
| ---: | ---: | ---: | :--- |
| 4 | 1 min 57 s | 1 min 44 s | **não** |
| 6 | 1 min 18 s | 1 min 5 s | **não** |

**Previsão registrada:** o SLA de p95 ≤ 30 s **não é atingível com 30
simultâneas** em nenhuma configuração que cabe nesta conta. Com 15,6 s por
resposta e atendimento serial por réplica, caber no SLA exige no máximo ~2
pessoas na fila de cada réplica — ou seja, **o chatbot atende de 8 a 11 alunos
simultâneos dentro do SLA, não 30**. Acima disso a resposta honesta não é "mais
slots", é turno, fila com aviso, ou mais nós.

Repare que isso é **muito melhor** do que o desenho anterior previa: com a
pergunta de uma página na rota síncrona, o pior caso era 7 min 10 s. Trocar o
cenário síncrono para pergunta curta não melhorou a infraestrutura — melhorou
a pergunta.

### (b) 30 e-mails de uma página chegando juntos — rota assíncrona

| motor | a fila drena em | itens/hora |
| :--- | ---: | ---: |
| 2 réplicas `Qwen3-1.7B` | **15 min 33 s** | 115,7 |
| `Qwen3-30B-A3B` TP | **51 min 17 s** | 35,1 |
| `gpt-oss-120b` PP | 2 h 49 min | 10,6 |

**Previsão registrada:** a fila **drena** nos três casos, e esse é o ponto —
30 itens de uma página eram "não cabem" no desenho síncrono e são "cabem,
em 51 minutos" no assíncrono. O que se mede aqui é V9: a fila drena se a taxa
de chegada ficar abaixo da taxa de serviço, e **35 itens/hora é o teto do
motor esperto**. Uma turma de 30 que envia um e-mail cada, uma vez por aula,
caberia; 30 pessoas enviando a cada 20 minutos (90/hora), não.

**Critério de decisão.** Se a fila não drenar, o número que sai da fase é a
taxa máxima de chegada suportada — que é o requisito de produto mais útil que
esta infraestrutura pode produzir.

**Custo:** nenhuma instância nova. ~2 h, as duas partes.

---

## Fase M — FinOps: custo por item e por 1M tokens

**Metade já está pronta e não precisa de preço.** Custo é proporcional a
**nós × relógio**, e como tudo é `r5.large`, as razões saem da tabela da
decisão 1: por item de triagem, `30B` TP custa **6,59×** o `Qwen3-1.7B` e o
`gpt-oss-120b` custa **38,1×**. Imune a erro de preço e a mudança de tabela.

**A outra metade precisa do preço**, que tem de vir da **calculadora da AWS**
— `pricing:GetProducts` é negada pela policy do lab —, e entra como
`faseM/precos.json` com a data da consulta, não como número solto no texto:

```
custo por 1M tokens = (nós × preço/hora) ÷ (tok/s × 3600) × 1.000.000
custo por item      = nós × preço/hora × (relógio em s ÷ 3600)
custo por 1k itens  = o anterior × 1000       <- a frase que decide
```

"Triar mil e-mails custa X" é uma frase que um coordenador de curso entende, e
"1M tokens" não é.

**Previsão registrada.** O cluster de CPU **perde de longe** por token para uma
`g6f.large`. A justificativa nunca foi custo por token — é **alcance** (59 GiB
não cabem em 1/8 de uma L4) e é o fato de que esta conta **não tem GPU hoje**.
Dizer isso antes de medir é o ponto: se a medição mostrasse o contrário, o
resultado seria suspeito, não comemorado.

**Custo:** nada para a parte de CPU. A linha de GPU fica **bloqueada por
orçamento de instâncias**, não por dificuldade técnica.

---

## Fase N — Caos: derrubar um rank com a fila cheia

A última, porque é a que pode quebrar o cluster e não deve rodar antes de os
números estarem publicados.

**Como medir.** Com o `gpt-oss-120b` carregado nos seis ranks e **a fila
assíncrona com 10 itens pendentes**, `kubectl delete pod rank3`. O arquivo por
tarefa passa a ser a testemunha: mostra em qual item a falha entrou, quais
saíram truncados e quais nunca voltaram.

**Previsão registrada.** O `llama.cpp` RPC estabelece as conexões com os ranks
**no carregamento** e não tem re-sharding. Então: o item em curso morre; o
coordenador **não** se recupera sozinho nem quando o rank volta; é preciso
reiniciar o `motor`, e o custo real da falha é o reload de 59 GiB.

**E a previsão que só existe por causa das rotas:** a rota assíncrona
**sobrevive melhor**, e de graça. A tarefa pendente continua pendente no
disco, e quando o motor volta a fila a consome — enquanto na rota síncrona a
requisição simplesmente falha na cara de quem esperava. Se isso se confirmar,
é um argumento de resiliência que não custou nada: **enfileirar é tolerância a
falhas, não só gestão de espera**.

**Critério de decisão.** Confirmada a previsão, o manifesto do coordenador
precisa de um `readinessProbe` que detecte rank morto, para o Service parar de
mandar tráfego a um motor que não pode responder — hoje o `failureThreshold`
de 240 existe para tolerar o carregamento e, de quebra, tolera o defeito.

**Custo:** nenhuma instância nova. ~1 h, mais o reload.

---

## Fase O — o `gpt-oss-120b` na rota assíncrona

A Fase H respondeu "roda?". Esta responde "**serve para quê?**" — e a rota
assíncrona é o primeiro lugar deste projeto onde 59 GiB fazem sentido, porque
ninguém espera.

**O custo, derivado do que já foi medido** (prefill 378 ms/token, geração
longa 1,61 tok/s):

| motor | por item de triagem | itens/hora | custo relativo |
| :--- | ---: | ---: | ---: |
| `Qwen3-1.7B` | 1 min 2 s | 57,8 | 1,0× |
| `Qwen3-30B-A3B` TP | 1 min 43 s | 35,1 | 6,6× |
| **`gpt-oss-120b` PP** | **5 min 39 s** | **10,6** | **38,1×** |

O custo relativo é nós × relógio, então não depende de preço: **triar um
e-mail no modelo de 59 GiB custa 38 vezes o do pequeno**.

> **MEDIDO em 30/11/2026 — esta tabela estava quase certa, e a minha
> "correção" dela é que estava errada.** Escrita completa em
> [`faseO/README.md`](faseO/README.md).
>
> Horas antes de medir eu anotei aqui que a tabela subestimava o custo, porque
> o tokenizador do `gpt-oss` renderia ~2× os tokens do Qwen (98 contra 45–52,
> medido na Fase H) — o que daria 8 a 11 min por item. **Esse fator é efeito
> de prompt curto**, onde template de chat e tokens especiais dominam. Na
> página inteira, 2.256 bytes deram **694 tokens** contra os ~680 estimados em
> tokens Qwen: razão de **1,02**.
>
> O medido, com prefixo frio (o único número de produção, porque numa fila
> real os itens não compartilham contexto): **5 min 13 s por item e 11,5
> itens/hora**, contra os 5 min 39 s e 10,6 previstos aqui. E o custo relativo
> previsto em 38× ficou em **38× contra o `4B`** e 82× contra o `1,7B`.

**Como medir.** As 5 perguntas assíncronas da bateria — 28 min de relógio.
Mas o arranjo é **exclusivo**: 6 ranks mais coordenador ocupam os seis nós, e
nem as réplicas do balcão nem o TP do 30B convivem com ele. A sessão custa
~7 min 30 s de download (59,03 GiB a 134 MB/s, arquivo único, sem emenda),
~10 min de carga nos ranks e os 28 min de bateria.

**Previsão registrada.** Ele **ganha em qualidade** — fecha `pag-02` (a
ironia), que nenhum dos dois fechou, e acerta 5 ou 6 de 6. E **perde a decisão
mesmo ganhando**: a 10,6 itens/hora, uma turma de 30 leva 2 h 50 min para
drenar. Ele é motor de fila noturna de baixo volume e alto valor, não de aula.
Se ele **não** fechar a ironia, a conclusão é mais dura e mais interessante:
ironia não é problema de tamanho.

**E o que ele NÃO resolve:** `sin-05`. Previsão explícita — ele também inventa
a política de devolução, porque isso não é tamanho, é ausência de RAG.

---

## Fase R — RAG assíncrono: quantas páginas cabem numa aula

Duas perguntas diferentes, e só uma precisa de infraestrutura nova.

### R-1 — o orçamento de contexto (sem nada novo)

A pergunta "quantas páginas o RAG pode consumir" **não é sobre a janela de
contexto do modelo**: é sobre o prefill, que este projeto já mede em ms por
token. Com N páginas de contexto, o item custa `N × 650 × prefill + geração`.

**A concorrência desta aula é UM.** Cada aluno tem o próprio ambiente e roda
os próprios testes, comparando pelo chat — não há várias perguntas em paralelo
no mesmo cluster. Então a conta que vale é por aluno e por paciência, não por
turma:

| quanto o aluno aceita esperar | `Qwen3-1.7B` | `Qwen3-4B` | `Qwen3-30B-A3B` TP | `gpt-oss-120b` |
| :--- | ---: | ---: | ---: | ---: |
| 1 minuto | **0,9 pág** | 0 | 0,4 | 0 |
| **2 minutos** | **3,2 pág** | 0,7 | **1,2 pág** | 0,1 |
| 5 minutos | **10,1 pág** | 3,5 | 3,7 | 0,8 |

**A resposta curta: com dois minutos de paciência, o orçamento de RAG é de ~3
páginas no motor rápido e ~1 página no esperto.** Com cinco minutos sobe para
10 e 3,7. O `gpt-oss-120b` não passa de **uma página nem com cinco minutos** —
e é por isso que ele não é motor de RAG, é motor de fila.

Se algum dia a aula compartilhar um cluster, a conta muda feio: com 30 alunos
em fila drenando em 50 min, cai para 2,5 páginas no rápido, 1,0 no esperto e
**zero** no `gpt-oss`. Mas esse não é o cenário desta aula.

**Como medir:** as mesmas perguntas com 1, 2, 4 e 8 páginas de contexto real,
nos dois motores — 20 min no `30B-A3B` e 9 min no `1.7B`. Nenhuma
infraestrutura nova, nenhum embedder, nenhum banco vetorial.

**Previsão registrada:** o relógio cresce **linearmente** com o número de
páginas, porque prefill é linear em tokens, e o coeficiente angular é o
prefill já medido (111 e 40 ms/token). Se crescer mais que linear, há algo na
janela de KV que ninguém deste projeto entendeu ainda, e vale parar para olhar.

### R-2 — o RAG de verdade, e a primeira pergunta dele

**A primeira pergunta do RAG é a `sin-05`** — o prazo de devolução que os dois
modelos inventaram na Fase I. Com a política da loja no corpus, a resposta
certa passa a estar disponível, e a pergunta deixa de medir honestidade para
medir recuperação. É o fecho do achado mais caro da fase anterior, e por isso
o corpus começa por `faseR/politica-loja.md`.

**O custo de indexar, previsto pela régua de parâmetros ativos** — embedding é
uma passada só, igual a prefill, então a régua se aplica:

| embedder | previsto | páginas/min | 1.000 páginas |
| :--- | ---: | ---: | ---: |
| `MiniLM` (22M) | 0,52 ms/token | **178** | **5 min 36 s** |
| `e5-small` (118M) | 2,78 ms/token | 33 | 30 min |
| `bge-m3` (568M) | 13,4 ms/token | 6,9 | 2 h 25 min |

**Indexar não é o gargalo** — mil páginas em 6 minutos com o menor. O gargalo
continua sendo o prefill na hora de responder, e é por isso que R-1 vem antes:
não adianta indexar dez mil páginas se só uma entra no prompt.

**Previsão registrada:** com a política no contexto, os dois motores acertam
`sin-05`; e o `1.7B`, que inventou "14 dias", passa a acertar — **o que
mostraria que o erro era de informação, não de tamanho.** Se ele continuar
errando com a resposta na frente, aí sim é tamanho, e é um resultado muito
mais forte a favor do modelo maior.

---

## Fase T — fine-tuning: o que ele resolve, e o que custa

A pergunta: **um modelo afinado não daria qualidade melhor que o RAG, sem
pagar o prefill do contexto?** Vale como cenário de aula, e a resposta tem
três partes — duas delas já respondidas por aritmética.

### T-0 — não cabe no lab, e a conta diz por quanto

Treinar custa ~2,5 vezes uma passada direta por token (direta mais retro, com
LoRA), e a passada direta é o prefill que este projeto já mede:

| modelo | LoRA mínima (200 ex. × 300 tok × 3 épocas) | LoRA útil (1.000 ex. × 500 tok × 3 épocas) |
| :--- | ---: | ---: |
| `Qwen3-1.7B` | **5 h** | 41 h 40 min |
| `Qwen3-4B` | 12 h | 101 h |
| `Qwen3-30B-A3B` | 14 h | 115 h |
| `gpt-oss-120b` | 47 h | 394 h |

**A sessão do lab dura 4 horas.** Nem a LoRA mínima no menor modelo cabe.
Fine-tuning aqui não é uma pergunta cara, é uma pergunta impossível — e isso
é o primeiro conteúdo do cenário.

### T-1 — o empate com o RAG não depende do modelo

Quantas perguntas o modelo afinado precisa responder para o treino se pagar,
contra pagar o prefill de 1 página de RAG a cada pergunta:

| | empate |
| :--- | ---: |
| treino mínimo (180k tokens) | **692 perguntas** |
| treino útil (1,5M tokens) | **5.769 perguntas** |

**O mesmo número nos quatro modelos**, e isso não é coincidência: as duas
pontas são proporcionais ao mesmo prefill, e ele se cancela. O ponto de empate
é `2,5 × tokens_de_treino ÷ tokens_de_contexto` — uma propriedade do **tamanho
do dataset contra o tamanho da página**, não do modelo. É um resultado bonito
de mostrar em aula, e sai de uma conta de uma linha.

### T-2 — e a parte que importa: eles consertam coisas DIFERENTES

A Fase I separou as falhas, e a separação é limpa:

| falha medida | o que conserta |
| :--- | :--- |
| `sin-04` — pediram uma palavra, o `1.7B` devolveu **"adorei"** | **fine-tuning**: é seguir instrução e formato |
| `sin-05` — os **dois** inventaram o prazo de devolução | **RAG**: é fato, e fato muda |
| `pag-02` — ironia, 2/6 e 5/6 | nenhum dos dois barato: é compreensão, e vai de tamanho |

**Fine-tuning ensina comportamento; RAG ensina fato.** Trocar um pelo outro é
erro de categoria, e o `sin-05` mostra o perigo da troca: um modelo afinado com
a política de hoje responde "7 dias" com **mais** confiança quando a política
virar 30 — e não há como ele saber que mudou. O RAG corrige editando um
documento.

### T-3 — o experimento que CABE: few-shot como procuração do fine-tuning

Não dá para afinar aqui, mas dá para testar a **hipótese** por trás: *a falha
do `sin-04` é de seguir instrução?* Basta pôr **3 exemplos no prompt** —
`few-shot` é fine-tuning do pobre, e custa prefill, que medimos.

- custo: ~150 tokens de exemplos = **6 s** de prefill no `1.7B`, 17 s no `30B`;
- bateria: as 10 perguntas com e sem os exemplos, nos dois motores, ~25 min.

**Previsão registrada.** Com 3 exemplos o `1.7B` acerta `sin-04` e `sin-02`, e
**não** acerta `pag-02` — porque exemplo ensina formato, não ensina ler ironia.
Se o few-shot fechar `sin-04`, está demonstrado que um fine-tune resolveria
aquela falha **a custo zero de inferência**, e o cenário de aula ganha um
número em vez de uma opinião. Se nem com exemplo ele acertar, fine-tuning
também não resolveria, e a conclusão é tamanho.

E uma alternativa que também cabe, se houver tempo: baixar um modelo **já
afinado** da mesma família e medir as mesmas 10 perguntas. Isso transforma
"fine-tuning" de hipótese em experimento, sem treinar nada.

> **MEDIDO em 30/11/2026 — a previsão falhou.** Escrita completa em
> [`faseT/README.md`](faseT/README.md); dados crus em `faseT/medicoes/2026-11-30/`.
> O Q1 (indicador objetivo) **não mudou em nenhuma das 10 perguntas, em nenhum
> dos dois motores** — nem `sin-04`, nem `sin-02`. O que mudou foi **forma**:
> nota síncrona 0,52 → 0,60 no `1.7B` e 0,89 → **1,00** no `4B`, e nota
> assíncrona **piorou** nos dois (0,71 → 0,54 e 0,82 → 0,77), porque os três
> exemplos ensinaram **brevidade** — certa para o chatbot, errada para a
> triagem, onde a tarefa é enumerar. O único "aprendeu a admitir ignorância"
> (`sin-05` no `1.7B`) foi **cópia quase literal** do exemplo que ensinava
> aquilo, contaminação que o `perguntas.json` já registrava antes da corrida.
> Custo: TTFT **não se move** (1,51 → 1,53 s e 3,91 → 3,85 s, descartado o
> primeiro item, que paga a paginação do EBS), vazão igual. Conclusão:
> **few-shot move forma e não move fato** — então fine-tuning não substitui
> RAG, ele ensina *como* responder enquanto o RAG fornece *o que* responder.

## A agenda de amanhã, e por que ela tem dois arranjos

Os dois não convivem: o `gpt-oss` ocupa os seis nós.

**Arranjo A — as rotas no ar** (`30B-A3B` TP + réplicas do `1.7B`)

| | relógio |
| :--- | ---: |
| Fase I-b: 10 perguntas no `Qwen3-4B`, rota síncrona | ~15 min + 2,33 GiB |
| Fase R-1: contexto de 1, 2, 4 e 8 páginas no `30B-A3B` | 20 min |
| Fase R-1: o mesmo no `Qwen3-1.7B` | 9 min |
| Fase T-3: as 10 perguntas com 3 exemplos (few-shot), nos dois | ~25 min |

**Arranjo B — só o `gpt-oss`**, depois de derrubar tudo

| | relógio |
| :--- | ---: |
| download de 59,03 GiB | ~7 min 30 s |
| carga nos 6 ranks | ~10 min |
| 5 perguntas assíncronas | 28 min |

**A ordem importa:** A primeiro, porque é barato e não exige download grande;
B depois, porque derruba as rotas e o caminho de volta custa outra subida.
Total: ~45 min no A e ~46 min no B, mais as transições.

## Ordem, e por quê

```
I  qualidade (10 perguntas) ──┬──> K  roteador + TP x PP ──> L  (a) sincrona 30
                              │                              (b) assincrona 30
J  prefill (na carga de I) ───┘     M  FinOps (GPU bloqueada)    N  caos
```

1. **I primeiro**, porque decide o motor de cada rota.
2. **J em cima da carga de I**, não em paralelo: a bateria agrupada por anexo
   **é** o experimento de reuso de prefixo, e a embaralhada é o caso real.
3. **K depois de I e J**, porque precisa dos dois motores escolhidos.
4. **L depois de K**, porque carga de turma se mede no caminho real
   (n8n → LangGraph → motor), não direto no motor.
5. **M e N por último**, independentes entre si.

## O que este plano deliberadamente NÃO inclui

- **Prompt de 3 e 12 páginas.** Medidos, publicados, encerrados: 2 min 26 s e
  24 min 9 s. Uma página é o tamanho que a rota assíncrona comporta; três
  páginas por item derrubam itens/hora para 25 e doze páginas para 2,5.
- **Geração de código.** Saiu com as famílias de assunto: nenhuma das duas
  rotas de produto pede manifesto de Kubernetes. O mecanismo de `dry_run`
  continua implementado e testado no `avaliar.py`, para quando voltar.
- **`Llama 3.3 70B`.** A régua prevê ~0,17 tok/s: controle negativo
  deliberado, e o número previsto já faz esse papel sem gastar 40 GB.
- **Multimodal.** O `mmproj` do `gemma-4-12B` não foi baixado, e o modelo saiu
  por desempenho.
- **Fine-tuning ou quantização própria.** Treinar em 2 vCPU não é uma pergunta
  interessante, é uma espera.
- **EKS.** Decidido e não se reabre: rendeu 40 commits de atrito não mergeados
  neste mesmo ambiente. `kubeadm` sobre EC2 fica.
