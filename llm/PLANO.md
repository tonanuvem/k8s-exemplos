# Plano das próximas fases (Fases I a N)

Escrito em 29/11/2026, depois de fechar as Fases A a H: 103 medições
consolidadas, nove modelos/topologias medidos, a fila `00` a `81` toda `ok`.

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
a resiliência — tudo que o plano original listou como entregável e que as oito
primeiras fases não tocaram.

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

**Por que é a primeira.** A Fase G recomendou réplicas de `Qwen3-1,7B` para a
sala de aula por relógio: 23,48 tok/s agregados e 41 s por resposta, contra
1 min 53 s do 30B. Mas **relógio não é acerto**, e `Qwen3-1,7B` tem 1,7 bilhão
de parâmetros contra 30 bilhões. É a única variável que pode derrubar a
recomendação, e tudo que vem depois — o roteamento, os fluxos, o custo —
depende de qual modelo vai na rota principal.

**Como medir.** Um conjunto **fixo** de ~30 perguntas de aula, versionado no
repositório como `faseI/perguntas.json`, em três famílias de 10:

| família | exemplo | por que entra |
| :--- | :--- | :--- |
| conceito | "o que o `podAntiAffinity` resolve?" | é o uso mais comum do assistente |
| código | "escreva um manifest de Deployment com 2 réplicas e limite de memória" | é onde um modelo pequeno costuma errar silenciosamente |
| correção de texto | um parágrafo com erros, pedir a versão corrigida | é a tarefa onde o modelo pequeno deve empatar |

As mesmas 30 para `Qwen3-1,7B`, `Qwen3-4B`, `Qwen3-8B` e `Qwen3-30B-A3B`,
`temperature=0`, com o `30B` servindo de **juiz comparativo** (par a par, A/B
cego, ordem sorteada).

**A ressalva fica registrada antes de rodar, não depois:** modelo julgando
modelo tem viés conhecido para resposta longa e para o estilo da própria
família — e aqui o juiz é da família Qwen, igual a três dos quatro
candidatos. Por isso o juiz não decide sozinho: as 10 de **código** são
verificadas por máquina (`kubectl apply --dry-run=server`, que aceita ou
recusa), e esse é o único eixo com veredito objetivo.

**Previsão registrada.** O `1,7B` empata em correção de texto, perde pouco em
conceito e **falha em código** — abaixo de 50% de manifests que passam no
`--dry-run`, contra >90% do `30B`. O `4B` fecha a maior parte da distância em
código (~75%) pagando 2,2× no relógio (3,44 contra 7,58 tok/s). Onde esta
previsão pode falhar: se o `1,7B` passar de 70% em código, o roteamento por
qualidade perde a razão de existir e a Fase K encolhe para um motor só.

**Critério de decisão.** Se a diferença de aceitação entre `1,7B` e `30B`
ficar dentro de ~10 pontos nas três famílias, réplicas do `1,7B` viram a
recomendação final e fechada. Se a diferença em código passar de 25 pontos, o
**Model Routing deixa de ser opcional e passa a ser obrigatório**.

**Custo:** nenhuma instância nova, nenhum download novo (os quatro GGUF já
estão em `/models`). ~2 h de execução.

---

## Fase J — Prefill: a única alavanca sobre o custo que domina

**O problema, em um número.** Em prompt de 2.000 tokens o prefill é
**1 min 14 s** no melhor caso (`Qwen3-1,7B`, 40 ms/token) e **9 min 11 s** no
pior (`gemma-4-12B`). Em 8.000 tokens, 17 a 24 minutos. É o maior custo do
projeto e as oito primeiras fases só o mediram — nenhuma tentou reduzi-lo.

**Como medir.** O `llama-server` tem mecanismos de reuso de prefixo e de
salvamento de estado de slot (`--cache-reuse`, `--slot-save-path` e afins —
**confirmar os nomes no `--help` do build b12818 antes de escrever o
manifesto**, porque este projeto já perdeu uma medição por presumir o
comportamento de um parâmetro). Três corridas, mesmo modelo, mesma janela:

1. prompt de 2.000 tokens, **duas vezes idêntico** — teto do ganho;
2. mesmo *system prompt* longo + pergunta diferente — o caso do assistente;
3. mesmo system prompt + **documento diferente** a cada vez — o caso RAG.

**Previsão registrada.** No caso 1 o TTFT cai mais de 70% (o prefixo todo é
reaproveitado). No caso 2 cai na proporção do que é prefixo comum. **No caso 3
o ganho é quase nulo** — o documento é a maior parte do prompt e muda sempre, e
cache de prefixo não ajuda quando o prefixo é o que muda.

Ou seja, a previsão é que **o cache resolve o assistente e não resolve o RAG**.
Se o caso 3 melhorar mais de 20%, o mecanismo faz algo que eu não entendi e
vale investigar antes de publicar.

**Critério de decisão.** Confirmada a previsão, a rota RAG passa a precisar de
outra coisa: prompt menor (chunks de 500 tokens em vez de 2.000), ou aceitar
que RAG nesta infraestrutura é assíncrono — manda a pergunta, volta depois.
Isso é decisão de produto, e é melhor tomá-la com o número na mão.

**Custo:** nenhuma instância nova. ~1 h.

---

## Fase K — Model Routing com dois motores, e os fluxos n8n versionados

O entregável de camada de cima, que o plano original pede e que ainda não
existe. Junta duas coisas porque são a mesma camada.

**Os dois motores já estão medidos**, e é isso que torna o roteamento
defensável em vez de enfeite:

| rota | motor | quando | relógio medido |
| :--- | :--- | :--- | ---: |
| `simples` | 4 réplicas `Qwen3-1,7B` (Service `motor`) | pergunta curta, aula | 41 s / 300 tok |
| `qualidade` | `Qwen3-30B-A3B` TP, 4 nós | contexto longo, código | 57 s / 300 tok |

**O desenho concreto do teste está em
[`EXPLICANDO-SIMPLES.md`](EXPLICANDO-SIMPLES.md#o-teste-de-verdade-que-falta-o-porteiro-que-escolhe-a-porta)**:
duas portas, 30 perguntas em 5 minutos com 80% curtas, e a porta esperta
servida **duas vezes** — uma em TP, outra em PP — para medir qual arquitetura
dá a melhor experiência de aula. Com a conta de máquinas que isso revela:
**escolher PP para a porta esperta custa metade da porta rápida**, porque o PP
precisa de uma máquina a mais só para o coordenador (5 contra 4) e só há 7.

**Como implementar.** O roteador decide no LangGraph por duas features baratas
(tamanho do prompt em tokens e presença de pedido de código), não por um
classificador que precise de inferência — porque um classificador custaria
outro motor. Os fluxos n8n saem como **JSON no repositório**, em
`faseK/fluxos/*.json`, importados por `n8n import:workflow --separate
--input=...`: foi decisão explícita do plano não documentar passo a passo de
UI, que não se versiona nem se revisa.

**Previsão registrada.** A camada de roteamento acrescenta menos de 100 ms,
desprezível contra dezenas de segundos de inferência. **Então o risco não é
latência: é o roteador decidir errado**, e é isso que precisa de número — taxa
de erro de roteamento contra os rótulos das 30 perguntas da Fase I.

**Critério de decisão.** Erro de roteamento acima de 20% e o roteamento piora
a experiência em vez de melhorar: manda pergunta fácil para o motor lento e
pergunta difícil para o motor que erra. Nesse caso, um motor só, escolhido
pela Fase I.

**Custo:** nenhuma instância nova (n8n e LangGraph já rodam no node5). ~3 h.

---

## Fase L — Uma turma de verdade: 30 requisições simultâneas

**O que falta saber.** A Fase G mediu até 8 e a curva já virou: 23,48 tok/s
com 4 simultâneas, **19,89 com 8**. Uma turma tem 30. A resposta não dá para
extrapolar com honestidade, porque entre 4 e 8 o comportamento mudou de
qualitativo (cada um no seu nó) para disputado (dois por nó).

**Como medir.** `NIVEIS='16 30' sh concorrencia.sh` sobre as 4 réplicas da
Fase G, e depois com 6 réplicas (os seis workers, aproveitando que o node6 já
existe desde a Fase H).

**Previsão registrada.** Com 4 réplicas e 30 simultâneas a vazão agregada fica
**perto de 20 tok/s** (o teto é a soma dos 2 vCPU por nó, já atingido em 8), o
que significa 9.000 tokens ÷ 20 = **7 min 30 s para a turma toda** e pior TTFT
na casa dos minutos. Com 6 réplicas, ~30 tok/s e ~5 min. Em outras palavras: a
previsão é que **30 alunos simultâneos não cabem**, e que a saída é turno, fila
com aviso de posição, ou mais nós — não mais slots.

**Critério de decisão.** Se o pior TTFT passar de 60 s, a interface precisa de
fila explícita com posição visível: um aluno que espera sem saber que está numa
fila conclui que o sistema travou. Isso é requisito de produto saindo de uma
medição, e é o tipo de achado que justifica a fase.

**Custo:** nenhuma instância nova. ~1 h.

---

## Fase M — FinOps: custo por 1M tokens, contra `1x g6f.large`

É a **linha obrigatória** do plano original, e a única que compara esta
arquitetura com a alternativa óbvia.

**Como medir.** Vazão já está medida; falta o preço. Os preços on-demand têm de
vir da **calculadora da AWS**, porque a `pricing:GetProducts` é negada pela
policy do lab — então entram no repositório como `faseM/precos.json` com a data
da consulta, não como número solto no texto. A conta é direta:

```
custo por 1M tokens = (nº de nós × preço/hora) ÷ (tok/s × 3600) × 1.000.000
```

Três linhas, todas com vazão medida: 4 réplicas de `Qwen3-1,7B` em 4
`r5.large`; `Qwen3-30B-A3B` TP em 4 `r5.large`; `gpt-oss-120b` em 6
`r5.large` + coordenador.

**Previsão registrada.** O cluster de CPU **perde de longe** por token para uma
`g6f.large`: a GPU fracionada deve entregar uma ordem de grandeza mais de
tok/s pelo preço de uma instância, contra quatro a sete das nossas. A
justificativa do cluster nunca foi custo por token — é **alcance** (o
`gpt-oss-120b` não roda na `g6f.large`: 59 GiB não cabem em 1/8 de uma L4) e é
o fato de que a conta deste lab **não tem GPU disponível hoje**.

Dizer isso antes de medir é o ponto: se a medição mostrasse o contrário, o
resultado seria suspeito, não comemorado.

**Custo:** nenhuma instância nova para a parte de CPU. A linha da GPU precisa
de **uma instância livre** — hoje não há — e a recomendação segue a mesma:
rodar fora do k8s, via SSH com a DLAMI `ami-08cd9f6cf45ce3c86`, porque é
baseline de nó único e evita device plugin. Fica **bloqueada por orçamento de
instâncias**, não por dificuldade técnica.

---

## Fase N — Caos: derrubar um rank durante a geração

A última, porque é a que pode quebrar o cluster e não deve rodar antes de os
números estarem publicados.

**Como medir.** Com o `gpt-oss-120b` carregado nos seis ranks e uma geração em
andamento, `kubectl delete pod rank3`. Medir: o que acontece com a requisição
em curso, o que acontece com as seguintes, se o coordenador se recupera quando
o rank volta, e quanto tempo custa o reload do modelo a partir do `/models`
local (sem download).

**Previsão registrada.** O `llama.cpp` RPC estabelece as conexões com os ranks
**no carregamento** e não tem re-sharding. Então: a requisição em curso morre; o
coordenador **não** se recupera sozinho nem quando o rank volta; é preciso
reiniciar o `motor` também, e o custo real da falha é o reload de 59 GiB da
RAM — que a Fase H mediu indiretamente em vários minutos. Se o coordenador
reconectar sozinho, é uma surpresa boa e merece registro em destaque.

**Critério de decisão.** Confirmada a previsão, o manifesto do coordenador
precisa de um `readinessProbe` que detecte rank morto, para o Service parar de
mandar tráfego a um motor que não pode responder — hoje o `failureThreshold`
de 240 existe para tolerar o carregamento e, de quebra, tolera também o
defeito.

**Custo:** nenhuma instância nova. ~1 h, mais o reload.

---

## Ordem, e por quê

```
I  qualidade  ──┬──> K  routing + fluxos n8n ──> L  turma de 30
                │
J  prefill    ──┘                               M  FinOps  (GPU bloqueada)
                                                 N  caos
```

1. **I primeiro**, porque decide o modelo e nada abaixo faz sentido sem isso.
2. **J em paralelo com I**, porque não depende de qual modelo vence: mede um
   mecanismo do motor, não um modelo.
3. **K depois de I e J**, porque precisa saber quais são os dois motores e se o
   cache muda a rota RAG.
4. **L depois de K**, porque carga de turma se mede no caminho real
   (n8n → LangGraph → motor), não direto no motor.
5. **M e N por último**, independentes entre si. M tem a parte de GPU
   bloqueada por falta de instância; a parte de CPU pode fechar sem ela.

## O que este plano deliberadamente NÃO inclui

- **`Llama 3.3 70B`.** A régua prevê ~0,17 tok/s: uma resposta de 100 tokens
  levaria 10 minutos. Vale como controle negativo deliberado — a prova de que
  caber na RAM não é o mesmo que ser utilizável — e o número previsto já faz
  esse papel sem gastar 40 GB de download e uma sessão de lab.
- **Multimodal.** O `gemma-4-12B` tem um `mmproj` que não foi baixado. Visão
  não está no escopo de nenhuma medição, e abrir esse eixo dobraria a matriz.
- **Fine-tuning ou quantização própria.** O projeto mede o que já existe
  publicado; treinar em 2 vCPU não é uma pergunta interessante, é uma espera.
- **EKS.** Decidido e não se reabre: rendeu 40 commits de atrito não mergeados
  neste mesmo ambiente. `kubeadm` sobre EC2 fica.
