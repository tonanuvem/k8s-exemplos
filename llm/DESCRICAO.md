> **Como ler este documento.** Ele cresceu em ordem **cronológica**: começa
> como o prompt que originou o projeto e vai acumulando o que cada bateria de
> medição descobriu — **inclusive as correções, que ficam no lugar onde o erro
> foi publicado**, não apagadas. É longo de propósito: é o registro do
> raciocínio, não o resumo dele.
>
> - Quer **os números**? [`README.md`](README.md) — tudo medido em duas tabelas.
> - Quer **o que vem agora**? [`PLANO.md`](PLANO.md) — Fases I a N.
> - Quer **os limites da conta**? [`AWSACADEMY-RESTRICOES.md`](AWSACADEMY-RESTRICOES.md).
> - Quer **o raciocínio**? Siga daqui. As seções em ordem de leitura útil:
>   [engines](#engines-lista-final-curadoria-já-feita-e-verificada) ·
>   [orçamento de instâncias](#orçamento-de-instâncias-e-fases-de-teste) ·
>   [modelos](#modelos-open-source-a-testar) ·
>   [KPIs](#4-indicadores-de-qualidade-e-métricas-kpis) ·
>   [matriz de decisão](#5-matriz-de-decisão-final) ·
>   [resultados da bateria](#resultados-da-bateria-de-2811-contexto-concorrência-e-1-nó-contra-4) ·
>   [quanto mais lento que o mercado](#tabela-comparativa-quantos-segundos-de-espera-de-verdade)
>
> **Oito fases medidas (A a H), 103 medições consolidadas.** As quatro regras
> de método que saíram de erros daqui — previsão registrada antes de medir,
> nonce por prompt, `prompt_tokens` lido do motor, vazão como tokens ÷ relógio
> — estão no fim do [`README.md`](README.md).

# Papel
Atue como um Arquiteto Sênior de MLOps, Infraestrutura de IA e SRE especializado em inferência distribuída de LLMs em clusters baseados exclusivamente em CPU (Kubernetes / AWS EC2).

# Contexto e Objetivo
Preciso construir um projeto completo de engenharia e benchmarking para avaliar na prática projetos open-source focados em **inferência distribuída de LLMs em CPU** — ou seja, soluções capazes de unir a RAM e a CPU de múltiplos nós via rede (Pipeline Parallelism, Tensor Parallelism ou Ring Partitioning) para rodar modelos maiores (ex: 7B, 14B ou 32B quantizados) que não caberiam na memória de uma única máquina pequena.

## Engines: lista final (curadoria já feita e verificada)

A lista de partida era `llama.cpp` RPC, `distributed-llama`, `Exo` e `Petals`,
com a instrução de avaliar alternativas mais modernas. **Essa avaliação está
feita** contra o hardware real. Os números abaixo são do cluster `genai` já
de pé (`r5.large`, AVX-512, ~8,7 GB/s de banda de memória agregada, **~3,6
Gbit/s** pod-a-pod com weave em MTU 8916) — ver "Medições no cluster". Resultado:

### Entram

| Engine | Paralelismo | Por quê |
| :--- | :--- | :--- |
| **`llama.cpp`** (`rpc-server` + `llama-server`) | Pipeline / layer splitting | Mais maduro (136k estrelas, commits diários), `llama-server` já OpenAI-compatible, aceita **qualquer GGUF** e **não exige 2^n nós** — é o que viabiliza a configuração de 5 ranks. PP dá RAM, não velocidade: é o piso de comparação. |
| **`distributed-llama`** | **Tensor parallelism** sobre Ethernet | "Optimized for ARM and **x86_64 AVX2**" — casa com o Broadwell deste lab. TP **agrega banda de memória**, e é a hipótese central: ~1,4 tok/s contra ~0,56 do PP num 32B. Limites reais: só **1, 2, 4… 2^n** nós, só quantização **`q40`** com buffer `q80`, e máximo de nós = número de KV heads. |
| **`prima.cpp`** (`OpenCPIL/prima.cpp`) | Piped-ring com prefetching | Derivado do `llama.cpp` desenhado **exatamente** para este cenário: dispositivos fracos e heterogêneos, mantendo pressão de memória abaixo de 10%. Aceita qualquer GGUF. **Ressalva:** os números do README (QwQ-32B a 11 tok/s) vêm de um cluster **com GPU/VRAM** — não são comparáveis a CPU pura. |

### Entra apenas como controle negativo

| Engine | Por quê |
| :--- | :--- |
| **`vLLM` CPU** | **Não** cai por AVX-512: a doc aceita `avx2` com "limited features". Cai porque o TP/PP do backend de CPU é **intra-máquina** — "each NUMA node is treated as a TP/PP rank", e "multi-node" não aparece na página. `.large` tem 1 socket, logo TP=1. Sem GGUF no backend de CPU. Vale rodar em **1 nó** para documentar por que a escolha óbvia não resolve CPU distribuído. |

### Descartados, com o motivo

| Projeto | Motivo |
| :--- | :--- |
| **`Exo`** | Backend é **MLX** (Apple). O próprio README: "A Mac and a Linux machine don't join each other". x86 em CPU não é onde ele vive. |
| **`Petals`** | Último push em **2024-09-07**, mais de dois anos. Abandonado. |
| **`KTransformers`** | Desenhado para híbrido **GPU+CPU** (offload de experts MoE). O lab não tem GPU de uso geral. |
| **`Ray`** | Orquestrador, não engine de inferência. |

> Reavaliar esta lista só se surgir engine nova com **TP multi-nó em CPU** e
> suporte a GGUF arbitrário — é a lacuna que hoje só o `distributed-llama`
> preenche, e com restrições pesadas.

# Por que integrar LangChain/LangGraph + n8n no projeto?
O projeto deve combinar duas camadas complementares acima do cluster de inferência, sem retrabalho, dividindo claramente as responsabilidades:

| Camada | Ferramenta | Papel na Arquitetura |
| :--- | :--- | :--- |
| **Processos e Visão Executiva** | **n8n** | Gatilhos (Webhook, E-mail, Agenda), integrações corporativas, roteamento de alto nível, aprovação humana (*Human-in-the-Loop*) e relatórios executivos. |
| **Lógica Complexa de IA** | **LangGraph (Python)** | Fluxos agênticos complexos, RAG avançado, avaliação rigorosa de métricas técnicas (TTFT, TPS) e testes de stress. |
| **Inferência Distribuída** | **Motor Distribuído (K8s)** | Execução do modelo distribuído na RAM/CPU dos nós, expondo uma API compatível com OpenAI. |

### 1. Papel Técnico — LangChain / LangGraph (ou SDK OpenAI-Compatible)
- **Portabilidade:** Permite trocar o motor de inferência distribuída alterando apenas a `base_url` e o nome do modelo, sem reescrever os testes.
- **Workloads Reais:** Vai além de prompts simples, testando **RAG** (prompts longos que estressam o *prefill* e a rede), **Structured Outputs (JSON)**, **Tool Calling** e fluxos multi-etapas com estado.
- **Resiliência e Observabilidade:** Facilita testes de *timeouts*, *retries* com *backoff* exponencial e medição exata de latência percebida vs. latência do motor.

### 2. Papel Executivo e de Orquestração — n8n
O n8n atua como a **ponte entre a infraestrutura pesada (Kubernetes/CPU) e a camada de negócios**, podendo chamar tanto os endpoints OpenAI-compatible diretamente (via nó de *AI Agent* ou *HTTP Request*) quanto acionar o serviço Python/LangGraph via Webhook:
- **Orquestrador Visual de Benchmarks e Relatórios Executivos:** Lê em lote uma planilha/banco com prompts de teste (curtos, longos, extração JSON), dispara simultaneamente para os clusters avaliados, captura tempo de resposta, tokens e taxa de sucesso, alimenta um dashboard (Google Sheets, Notion ou Postgres/Grafana) e envia um **resumo executivo automático** (e-mail/Slack/Markdown).
- **"Diagrama Vivo" para Visão Executiva e Governança:** Transforma código Python e pods K8s (caixa-preta para diretoria/clientes) em um canvas visual onde a documentação é o próprio sistema rodando (*Gatilho → Dados → Inferência no Cluster CPU → Validação → Ação*), oferecendo **auditoria passo a passo** pelo histórico de execuções e pausas de **Human-in-the-Loop** para validação humana antes de ações críticas.
- **Roteamento Inteligente (FinOps) e Resiliência:** Um nó inicial classifica a complexidade da demanda (**Model Routing**: tarefas simples → 1 nó rápido com modelo 7B; análises complexas → cluster distribuído 14B/32B). Em caso de queda de um pod worker ou timeout, o **Error Trigger** do n8n captura a falha e executa **fallback automático** para um modelo menor ou API externa, evitando queda no processo de negócio.

# Orçamento de Instâncias e Fases de Teste

**Orçamento do projeto: 8 instâncias.** O limite da conta é 9 (somando todos os
labs) e 1 `t2.large` fica dedicada ao gerenciamento via code-server.

## O impacto real de 8 em vez de 9

O `distributed-llama` só roda em **2^n** nós (raiz + 2^n−1 workers). Com 8
instâncias para o cluster, o máximo é 1 master + 7 workers — e **7 não é 2^n**.
Então:

- **2³ = 8 ranks sai de cena.** Precisaria de 8 workers, logo 9 instâncias de
  cluster. A alternativa — tirar o taint do master e usá-lo como rank — está
  descartada: o master tem **950m de CPU alocável contra 1500m de um worker**, e
  em PP/TP cada token espera o rank mais lento, então o cluster passaria a medir
  o control plane. Pior: etcd sem HA, inanição de CPU derruba a rodada no meio.
- **2² = 4 ranks passa a ser o teto prático.**

## Por que isso custa pouco: trocar o tipo compensa o nó perdido

| Arranjo | RAM útil total | 70B Q40 (40 GB) | Instâncias |
| :--- | :--- | :--- | :--- |
| 8x `t2.large` | ~50 GiB (6,3 por nó) | 5 GB/rank, sobra 1,3 GiB — apertado | **9** (estoura) |
| **4x `r5.large`** | **~57 GiB** (14,3 por nó) | **10 GB/rank, sobra ~4 GiB** | **5** |

**4 ranks de `r5.large` alcançam modelos maiores que 8 ranks de `t2.large`, com
metade das instâncias.** A redução de 9 para 8 só machuca quem insiste no
`t2.large`. (RAM útil = total menos ~1,4 GiB de SO + kubelet + CNI, medido.)

## Alocação em fases — o uso normal nunca passa de 7

Os cenários do item 3 não precisam coexistir. Separe em fases e o pico cai:

**Fase A — anel distribuído (4 ranks):** 1 master + 4x `r5.large` (ranks) +
1 nó de aplicação (n8n, LangGraph, Prometheus) = **6 de cluster + 1 code-server = 7**.

**Fase B — baseline e controle GPU:** 1 master + 1x `r5.large` (baseline de 1 nó,
mesmo tipo dos ranks, senão não é comparável) + 1x `g6f.large` (controle GPU) +
1 nó de aplicação = **4 de cluster + 1 code-server = 5**.

O nó de aplicação fica **fora** dos ranks de propósito: coletar métricas carrega
o apiserver e o Prometheus justamente durante a medição, e num rank isso
contaminaria o resultado.

As fases A e B são o uso normal e nunca passam de 7 instâncias. A **Fase C**,
abaixo, é a exceção deliberada: vai a 9 e troca o cluster k8s pelos 8 ranks.

## Fase C — cenário extremo: 8 ranks (2³)

O `distributed-llama` em 2³ é o dado mais interessante do projeto: é a curva de
escala do tensor parallelism em 1 → 2 → 4 → **8** ranks, que responde se a
rede morde conforme os ranks crescem — pergunta que ficou mais interessante
depois que o MTU 8916 levou o pod-a-pod de 285 Mbit/s para ~3,6 Gbit/s.
Mas exige 8 nós de inferência, e o orçamento normal não tem.

**O que 8 ranks compram de fato** (capacidade útil: 5x `r5.large` = 76,8 GB,
8x = 122,8 GB):

| Modelo | Q4 | 5 ranks | 8 ranks |
| :--- | :--- | :--- | :--- |
| `gpt-oss-120b` | 63,4 GB | cabe, ~13 GB livres | cabe, ~59 GB livres |
| `Mistral-Small-4-119B` | 73,8 GB (69,5 em Q4_K_S) | **no limite**, ~3 GB para KV | confortável |
| `Devstral-2-123B` | 74,9 GB (71,2 em Q4_K_S) | **no limite**, ~2 GB para KV | confortável |
| `GLM-5.3-Flash` e acima | ≥ 199,7 GB | não | **não** |

Ou seja: **8 ranks não desbloqueiam nenhuma família nova** — tudo o que existe
em GGUF abaixo de 122,8 GB também cabe em 5 ranks, em `Q4_K_S`. O que eles
compram é (a) a margem de KV cache que torna os 120B usáveis em contexto de
4.096 tokens, e (b) o ponto 2³ da curva de TP.

### Como NÃO fazer: destruir a VM do code-server

Tentador, porque libera a nona instância. Mas essa VM guarda, **só nela**:

- `~/environment/config/shift/terraform.tfstate` (33 KB, **sem backend remoto**) —
  perdê-lo deixa os nós órfãos: não há mais `terraform destroy`, e um `apply`
  posterior tentaria recriar tudo, justamente o caminho para estourar o limite
  de 9 com a punição silenciosa;
- `~/environment/labsuser.pem`, a chave de acesso a todos os nós.

E mesmo resolvendo isso, sobram dois problemas: com os 8 workers todos virando
ranks, **o plano de aplicação (n8n, LangGraph, Prometheus) fica sem casa** — e
colocá-lo num rank contamina a medição, que é o que este plano evita o tempo
todo — e não resta host de orquestração para rodar terraform e ansible.

### Como fazer: derrubar o Kubernetes, não o code-server

**O teste de 8 ranks não precisa de Kubernetes.** O `distributed-llama` é um
binário raiz conversando com binários worker sobre TCP; o cluster k8s é
andaime para a camada n8n/LangGraph, não para medir a engine. Então:

1. `terraform destroy` do cluster (libera master + 3 workers);
2. subir **8x `r5.large`** cruas na mesma AZ, com o `dllama` direto via SSH;
3. 8 + code-server = **9 instâncias, 18 de 32 vCPU** — o state, a chave e o host
   de orquestração continuam de pé;
4. rodar a curva 1 → 2 → 4 → 8 ranks no mesmo modelo, medindo `TTFT` e `TPS`;
5. destruir as 8 e reconstruir o cluster k8s para as fases A e B.

Mesmo 2³, sem perder nada. **Pré-requisito inegociável:** antes de qualquer
destroy, copiar `terraform.tfstate` e `labsuser.pem` para fora da VM (34 KB no
total) — ou, melhor, migrar o state para um bucket S3 com o `LabInstanceProfile`.

> **Testado, e a resposta é não:** instância **parada conta** para o limite de
> 9. Com 1 running + 4 stopped na conta, um apply de mais 6 levaria a 11; o
> excedente era 2, e **exatamente 2 foram mortas no nascimento**, com
> `Client.UserInitiatedShutdown`. Portanto **não dá** para manter as 8 criadas
> e ligar só as da fase: para liberar vaga, só terminando. O fatiamento em
> fases acima deixa de ser economia e passa a ser obrigatório.

# Medições no cluster (genai, 2026-11-27)

O cluster do plano está de pé: 6x `r5.large` em `us-east-1a`, k8s v1.37.3,
weave em MTU 8916. Comparado ao `shift` (4x `t2.large`, MTU 1376) que serviu
de base para as estimativas iniciais:

| Métrica | `t2.large` | **`r5.large`** | |
| :--- | :--- | :--- | :--- |
| RAM útil por worker | ~6,3 GiB | **~13,7 GiB** | +117% |
| `avx512f` | não | **sim** | — |
| Latência pod-a-pod (RTT) | 1,102 ms | **0,459 ms** | −58% |
| Throughput pod-a-pod | ~285 Mbit/s | **~3.600 Mbit/s** | **~12,6x** |
| Banda de memória (2 threads) | ~11,0 GB/s | ~8,7 GB/s | −21% |

**A rede deixou de ser o gargalo.** Com 12,6x mais banda e metade da
latência, quem limita agora é a memória. Recalculando a hipótese central
para o 32B Q4 (19,5 GB) em 4 ranks:

```
PP  leitura sequencial:  19,5 / 8,7                    = 2,24 s  -> ~0,45 tok/s
TP  leitura paralela:     4,9 / 8,7                    = 0,56 s
    + rede: ~3,8 MB/token a 450 MB/s                   = 0,01 s
    + 128 coletivas x 0,46 ms                          = 0,06 s
                                               total   = 0,63 s  -> ~1,6 tok/s
```

**TP deve ficar ~3,5x acima do PP**, contra os ~2,5x estimados antes do MTU.
A diferença vem do imposto de rede ter caído quase a zero.

> Duas ressalvas honestas. A banda de memória é medida por proxy (leitura de
> tmpfs, não STREAM): serve para ordem de grandeza. E o agregado de 2 threads
> deu **menor** no `r5.large` que no `t2.large`, o que é contraintuitivo —
> pode ser ruído do proxy ou burst do t2. Vale refazer com ferramenta própria
> antes de tirar conclusão forte desse número isolado.

# Fase A executada: 4 ranks medidos (2026-11-27)

Primeira execução real da Fase A no cluster `genai`. Manifests em
[`fase2/`](fase2) (camada de aplicação) e [`faseA/`](faseA) (ranks + motor).

`Qwen3-30B-A3B` em Q4_K_M (**17,3 GiB**, 18.556.685.824 bytes) repartido entre
**4 `r5.large`** por `llama.cpp` RPC, coordenador no `node5`.

| Métrica | Medido | O que o plano previa |
| :--- | :--- | :--- |
| Geração | **4,09 tok/s** | ~5 tok/s (MoE de ~3B ativos) |
| TTFT | **0,30 s** | — |
| Prefill (pelo motor) | 5 tok em 1,06 s | — |

> Esse número estava certo. A Fase B o "corrigiu" para ~11 ms/token e **a
> correção é que estava errada**: os 11 ms vinham de cache de KV, não de
> prefill. Re-medido com nonce, o prefill do `llama.cpp` é **162 ms/token**
> com 47 tokens e **111 ms/token** com 2.040 — ver a retratação na Fase B.
| RAM somada nos 4 ranks | **~18,0 GiB** | 17,3 GiB + overhead |

A estimativa de MoE do plano se confirmou na ordem de grandeza: **4,09 contra
~5 tok/s previstos**, e contra os ~0,6 tok/s projetados para um denso de
footprint parecido. O argumento central de que MoE muda tudo em CPU está
sustentado por medição, não só por aritmética.

Distribuição real (RAM por pod): rank1 4.886 MiB, rank2 4.342, rank3 4.342,
rank4 4.442. Nenhum nó isolado comportaria o modelo — `r5.large` tem 14,3 GiB
úteis.

## Duas descobertas que mudam o método

**1. TTFT em modelo híbrido mede o que você não vê.** A primeira medição deu
TTFT de **37 s** com prompt de 10 tokens. O `Qwen3` gera um bloco de raciocínio
antes da resposta; no `llama.cpp` ele sai em `reasoning_content`, e **no
streaming não chega como chunk nenhum**. O TTFT ingênuo cronometra ~140 tokens
invisíveis — 37 s onde o prefill real é 0,3 s, fator de 100. Medição agora roda
com `enable_thinking: false`.

> **Regra para as próximas fases:** todo TTFT deve declarar se o raciocínio
> estava ligado. Comparar engines com esse flag divergente mede o template do
> modelo, não a engine.

**2. As imagens oficiais do llama.cpp não têm RPC.** Nem `:server` nem `:full`
trazem `ggml-rpc-server` ou `libggml-rpc.so` — a flag `--rpc` aparece no
`--help` porque está no parser, mas o backend não está compilado. Os binários
vêm da release do GitHub (`b12818`) por `initContainer`. Detalhe em
[`faseA/00-binarios.md`](faseA/00-binarios.md).

## A portabilidade da camada de cima: verificada

O coordenador da Fase A herda o label `app: motor` e responde no **mesmo
Service** `motor:8080` que o motor provisório de 1 nó. Trocar 0,5B em 1 nó por
30B em 4 ranks custou **uma variável de ambiente** (`MOTOR_MODELO`); n8n e
LangGraph não mudaram uma linha. O que o plano afirmava sobre trocar só a
`base_url` está agora testado.

## O que a Fase A ainda não cobriu

- **Prompt longo (RAG)**, que é o que estressa prefill e rede.
- **Baseline de 1 nó** (`Devstral-Small-2-24B`) para dimensionar o ganho.
- **`distributed-llama`** — feito na Fase B, abaixo.

# Fase B executada: TP ganha em tudo que foi medido (28/11/2026)

A hipótese central do plano — tensor parallelism supera pipeline parallelism em
CPU — foi testada. Manifests em [`faseB/`](faseB), detalhamento e retratação em
[`faseB/README.md`](faseB/README.md).

Mesmo `Qwen3-30B-A3B` (Q40, 17,0 GiB, 18.287.927.440 bytes), 4 nós, mesmo
caminho de rede, 3 execuções cada. Harness comum em [`medir.sh`](medir.sh),
criado nesta fase justamente para que as fases fiquem comparáveis.

Tudo com **nonce novo em cada execução** (ver a correção abaixo) e
`prompt_tokens` contado pelo próprio motor.

| | PP — Fase A | TP — Fase B | |
| :--- | ---: | ---: | :--- |
| **prefill**, ~46 tokens | 162 ms/token | **111 ms/token** | TP 1,5× |
| **prefill**, 2.040 tokens | **111 ms/token** | 118 ms/token | empate |
| **geração**, prompt curto | 4,01 tok/s | **5,79 tok/s** | TP +44% |
| **geração**, 2.040 tokens | 1,91 tok/s | **4,93 tok/s** | **TP 2,6×** |
| RAM somada | 17,6 GiB (4 ranks) | 19,7 GiB (root + 3 workers) | |
| Máquinas envolvidas | 5 | 4 | |

**O que decide não é o prefill, é como a geração degrada com contexto:**

| | prompt curto | 2.040 tokens | queda |
| :--- | ---: | ---: | ---: |
| PP | 4,01 tok/s | 1,91 tok/s | **−52%** |
| TP | 5,79 tok/s | 4,93 tok/s | −15% |

Em pipeline, a atenção sobre um KV de 2.040 tokens atravessa os ranks em
sequência e a geração cai pela metade. Em tensor parallelism cada nó tem sua
fatia do KV e calcula em paralelo. **Logo o RAG — que era onde a versão errada
desta seção mandava usar PP — é exatamente onde TP ganha mais.** Não houve
cenário medido em que PP vencesse. E TP ganhou com 4 máquinas contra 5.

## ⚠️ A primeira comparação de prefill estava errada: era cache

A versão de 27/11 desta seção afirmava **"PP 12× mais rápido no prefill"**, com
~11 ms/token contra ~132 ms/token. **Retratado.** Os 11 ms/token não eram
prefill: as três execuções mandavam o *mesmo* prompt, e o `llama-server`
reaproveita o KV cache do slot — as execuções 2 e 3 não processaram prompt
nenhum. A execução 1, a única que fez prefill, deu 5,02 s, e eu a descartei
como "aquecimento".

E as duas engines têm política de cache **diferente**: o `NaiveCache` do
`dllama-api` só acerta quando a conversa cresce (`messages.size() > cacheSize`),
então prompt repetido não acerta nada. O número de uma engine vinha com cache e
o da outra sem — a comparação comparava cache, não engine.

O `medir.sh` agora põe um **nonce aleatório na primeira posição** de cada
prompt (cache de prefixo só reaproveita prefixo comum, então nonce no fim não
resolveria) e lê `usage.prompt_tokens` do próprio motor em vez de estimar.
Re-medido:

| prefill real (com nonce) | 47 tokens | 2.040 tokens |
| :--- | ---: | ---: |
| Fase A — PP | 162 ms/token | 111 ms/token |

Isso reabilita o número original da Fase A (212 ms/token), que eu havia
"corrigido" por engano. E o prefill fica **mais barato por token quanto maior o
prompt** — o batch amortiza.

Re-medido com nonce nas duas fases, o prefill **empata**: 162 → 111 ms/token no
`llama.cpp` conforme o prompt cresce (o lote amortiza) contra 111 → 118
ms/token no `dllama` (praticamente plano). Nada que se pareça com 12×.

> **Regra:** toda medição de prefill tem de declarar o que fez contra o cache.
> Sem isso você mede a política de cache da engine — coisa real e útil, mas que
> não é prefill e é diferente em cada engine.

O achado que só o prompt longo deu é o da tabela acima: a queda da geração com
contexto, que nenhuma medição anterior mostrava porque todas usavam prompt
curto. **Para RAG esse número pesa mais que o prefill**, que se paga uma vez
só, e é ele que decide a comparação.

## O ganho de geração do TP, e o mecanismo na CPU

| | CPU por nó durante a inferência |
| :--- | ---: |
| Fase A — ranks | 357m, 387m, 403m, 487m |
| Fase B — workers | 1662m, 1664m, 1754m |

Em pipeline o token atravessa os ranks em sequência — enquanto um trabalha, os
outros esperam, e 4 máquinas entregam pouco mais que uma. Em tensor parallelism
os 4 nós computam a mesma camada ao mesmo tempo.

**Mas o ganho para em 44% e não em 4×, e não é por causa da rede.** Medido:
contadores `bw_out_allowance_exceeded` do Nitro em **zero** depois de uma
bateria inteira em TP (o burst de crédito do `r5.large` nunca chegou a ser
cobrado), volume de sincronismo de **~3 Mbit/s** contra ~3.600 Mbit/s pod-a-pod
disponíveis, e RTT entre nós de **0,198 ms**, o que dá ~9,6 ms de piso de
sincronismo nas 48 camadas contra ~200 ms por token. O que sobra, e que **não
foi isolado**, é a eficiência de fatiar cada matmul em 4 (GEMM estreito, pior
vetorização e cache) mais 48 barreiras por token esperando o nó mais lento.
Detalhe e reprodução em [`faseB/README.md`](faseB/README.md) e
[`rede.sh`](rede.sh).

E TP ganhou com **menos hardware**: em PP o coordenador fica fora dos ranks
(5 máquinas), em TP o root é um dos 4.

A matriz de decisão por cenário (TP para geração, PP para RAG) **caiu junto com
o 12×**: medido, TP ganha nos dois cenários e ganha mais no RAG.

## Restrições do `distributed-llama` que o plano não previa

- **Não publica binário nem imagem**, e o `Makefile` usa `-march=native`.
  Solução: `initContainer` compila no próprio nó e cacheia (~90 s, uma vez por
  nó). Ver [`faseB/00-binarios.md`](faseB/00-binarios.md).
- **Não lê GGUF.** Formato próprio (`.m`), só `q40` com buffer `q80` ou `f32`
  com `f32`. Há conversão pronta no HuggingFace para o Qwen3-30B-A3B, em 5
  partes de até 4 GiB que se emendam em sequência.
- **O layout de disco amarra a topologia.** O root precisa do arquivo em disco
  e conta dentro dos 2^n nós; como o volume de 80 GB só existe no `node5`, o
  root vai lá e sobram 3 vagas de worker — o `node4` fica ocioso. No
  `llama.cpp` RPC isso não acontece, porque o dono do arquivo está fora dos
  ranks.
- **A readiness probe óbvia está errada.** O worker fecha o socket de escuta
  enquanto a sessão dura, então uma probe de TCP marca o pod NotReady e o tira
  dos endpoints do Service — o que quebraria uma reconexão do root.
- **O `dllama-api` não loga no stdout do container** (buffer sem tty). Para
  diagnosticar a subida, olhar o log dos workers.

## O interruptor de raciocínio não é portável

O `dllama-api` **ignora** `chat_template_kwargs` — monta o template em C++ e só
expõe `--chat-template`. O `enable_thinking: false` da Fase A não tem efeito
aqui. O `/no_think` no prompt funciona nas duas engines, e por isso entrou no
prompt padrão do `medir.sh`.

Surpresa: nesta engine o Qwen3 **não gerou bloco de raciocínio nem sem o
`/no_think`**. A armadilha de fator 100 da Fase A não reproduz. O que confirma
a regra em vez de dispensá-la: todo TTFT tem de declarar com que template foi
tirado, porque o template é da engine, não do modelo.

## A camada de cima, pela terceira vez

O root da Fase B herda `app: motor` e responde no mesmo `motor:8080`. Três
engines diferentes (0,5B em 1 nó, PP em 4 ranks, TP em 4 nós) servidas pelo
mesmo Service, sem n8n nem LangGraph mudarem uma linha.

## O que a Fase B não cobriu

- **Contexto ainda maior** (8k, 16k). A 2.040 tokens a geração do PP já caiu
  52% e a do TP 15%; saber se a curva do TP também desaba em algum ponto é o
  que fecha o caso para RAG de verdade. Exige subir o `--max-seq-len`, hoje em
  4.096 nas duas fases.
- **Cache de prefixo medido como feature**, e não como contaminação: o
  reaproveitamento de KV do `llama-server` vale muito em uso real (chat
  multi-turno com system prompt longo) e o `dllama` só o tem para conversa que
  cresce.
- **`--nbatches`**, botão intocado.
- **Baseline de 1 nó** para dimensionar o ganho absoluto.
- **TP em 2 nós**, que daria a curva de escalonamento (2 → 4) e diria se vale
  quebrar o layout de disco para usar os 4 nós "certos".

# Camada de aplicação: o que o prompt longo obrigou a mexer (28/11/2026)

## O cliente desiste antes do motor — duas vezes, em duas camadas

O prompt longo quebrou **no cliente** nas duas camadas do caminho, com o motor
trabalhando normalmente. É a mesma classe de bug, e vale como regra para
qualquer front que entre depois:

| camada | limite | default | o que medimos |
| :--- | :--- | ---: | ---: |
| LangGraph (`langchain-openai`) | sem chunk no stream | **120 s** | TTFT de 240 s |
| n8n (nó HTTP Request) | leitura do corpo da resposta | **300 s** | ~255 s na Fase A |

O do LangGraph estourou e devolvia `Internal Server Error`. O do n8n **passou
raspando**: 255 s contra 300 s de teto, 45 s de margem — um prompt um pouco
maior e o nó falharia sem nada no log do motor. Os dois são defaults pensados
para GPU, onde TTFT de minutos não existe.

Corrigido nos manifests:

```
LANGCHAIN_OPENAI_STREAM_CHUNK_TIMEOUT_S = 1800   (fase2/20-langgraph.yaml)
N8N_HTTP_RESPONSE_BODY_READ_TIMEOUT     = 3600000 (fase2/30-n8n.yaml)
```

Em 1800/3600 s em vez de desligados: continuam pegando conexão de fato morta.

## Dono do n8n definido por ambiente, não pelo wizard

O n8n abria o wizard de cadastro a cada recriação do lab, e **quem chegasse
primeiro virava dono** — com o security group aberto para a internet, um
problema real e não teórico.

A partir do n8n 2.17 existe `N8N_INSTANCE_OWNER_MANAGED_BY_ENV`, confirmado no
código da imagem 2.50.3 que está rodando
(`dist/instance-settings-loader/loaders/owner.instance-settings-loader.js`):

```
N8N_INSTANCE_OWNER_MANAGED_BY_ENV = true
N8N_INSTANCE_OWNER_EMAIL          = admin@admin.com
N8N_INSTANCE_OWNER_PASSWORD_HASH  = <bcrypt>
N8N_INSTANCE_OWNER_FIRST_NAME / _LAST_NAME
```

Dois detalhes que só o código conta:

1. A senha entra como **hash bcrypt** (validado contra
   `/^\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}$/`) e o loader chama `setupOwner`
   com `passwordIsHashed: true`. Isso **contorna a política de senha forte** do
   n8n (8+ caracteres, um número, uma maiúscula) — é o único jeito de ter uma
   senha curta de sala de aula.
2. O loader usa `overwriteExisting: true`: **a cada start do pod o dono volta
   para o que está na variável.** Trocar a senha pela UI não sobrevive a um
   restart. Proposital para o lab, armadilha em produção.

Gerar o hash com a própria lib do n8n, em vez de adivinhar formato:

```bash
kubectl -n llm exec deploy/n8n -c n8n -- node -e \
  "console.log(require('/usr/local/lib/node_modules/n8n/node_modules/bcryptjs').hashSync('SENHA',10))"
```

Verificado: `POST /rest/login` devolve 200 com o usuário `FIAP Lab`.

## O "AI Assistant" do n8n pode apontar para o nosso motor

Levantado no código da 2.50.3 — a família `N8N_INSTANCE_AI_*` tem 40
variáveis, e três interessam:

```
N8N_INSTANCE_AI_ENABLED       (default false)
N8N_INSTANCE_AI_MODEL
N8N_INSTANCE_AI_MODEL_URL     <- aceita endpoint OpenAI-compatível qualquer
N8N_INSTANCE_AI_MODEL_API_KEY
```

Ou seja, o assistente do n8n pode rodar no `motor:8080` do próprio cluster, o
que é a tese do projeto aplicada ao n8n. **Mas não deve funcionar útil hoje**, e
vale dizer antes de ligar:

- O assistente é um **agente**: tool calling, múltiplos passos, system prompt
  longo. O default `N8N_INSTANCE_AI_OBSERVATION_MAX_WINDOW_TOKENS` é **200.000
  tokens**; nosso `--max-seq-len` é **4.096**.
- A 4,93 tok/s, cada passo do agente custa minutos.
- O tool calling do `dllama-api` é um *prompt hack*: ele injeta instrução de
  responder JSON e tenta achar um fragmento JSON no fim da saída
  (`tryBuildToolsSystemPrompt`, `tryFindJsonFragmentAtEnd`). Não é tool calling
  nativo com gramática.

Então ficou **levantado e não ligado**. O caminho realista para um assistente
local é um modelo pequeno dedicado, não o 30B distribuído que serve o `motor`.

### O que isso vira: Model Routing com dois motores, não um

Isso converge com o item (b) dos entregáveis — *Model Routing* — que hoje só
existe pela metade: o nó `classificar` do LangGraph já rotula
`simples`/`complexo`, mas as duas rotas vão para o mesmo motor. A medição deu
o argumento que faltava para completá-lo:

| rota | motor | para quê |
| :--- | :--- | :--- |
| `simples` | **1 nó, modelo pequeno** | assistente do n8n, classificação, extração, respostas curtas |
| `complexo` | 4 nós, `Qwen3-30B-A3B` em TP | análise, resumo longo, raciocínio |

Dois critérios vão escolher o modelo pequeno, e **nenhum dos dois é tok/s**:

1. **Janela de contexto.** O agente do n8n tem prompt de sistema longo e
   histórico; com 4.096 tokens nada funciona. Precisa de 32k, e isso é barato
   num modelo pequeno — o KV é proporcional ao tamanho do modelo.
2. **Tool calling de verdade.** O `dllama-api` improvisa com injeção de prompt
   e varredura de JSON. O `llama-server` tem *grammar* e `tools` nativos, então
   a rota `simples` deve rodar em **`llama.cpp` num nó**, não em
   `distributed-llama` — a engine que perdeu a comparação de inferência
   distribuída é a certa para esta rota.

Fica como fase seguinte, e ela fecha de uma vez três pendências: baseline de
1 nó (que o plano de testes pede e ainda falta), Model Routing completo, e o
assistente do n8n.

## O endpoint no IP privado sobreviveu a um stop/start real

A sessão do AWS Academy expirou e parou as instâncias. Ao voltar, os IPs
públicos mudaram todos (`3.93.234.173` → `44.203.85.157` no master) e o cluster
subiu com os **6 nós `Ready`**, `server: https://10.2.1.36:6443` no kubeconfig.

É a primeira validação em ciclo real da correção que move o
`--control-plane-endpoint` para o IP privado. Com o IP público no endpoint, o
certificado e o kubeconfig apontariam para um endereço que não existe mais, e o
cluster só voltaria com `kubeadm init` de novo.

De quebra, o Kubernetes convergiu sozinho para o estado desejado: a Fase B
estava escalada para 1 quando o lab caiu, e voltou de pé — pesos redistribuídos
pelos 3 workers — sem ninguém mandar.

# Fase C preparada: 1 nó contra 4 nós, mesmo modelo (28/11/2026)

Manifests em [`faseC/`](faseC). **Montada e não rodada** — o 8k estava medindo
e duas baterias ao mesmo tempo contaminariam as duas.

É o "Baseline vs. Distribuído" que o plano de testes pede desde o início e que
nunca foi feito, por um motivo concreto: o `Qwen3-30B-A3B` das Fases A e B
**não cabe num `r5.large`**, então com ele a pergunta "distribuir vale a pena?"
não tem como ser respondida — distribuir é a única opção.

O `Qwen3-8B` (denso, **4,68 GiB** em Q4_K_M) resolve isso: cabe em um nó com
folga para KV de 16k *e* distribui em 4. Mesma família Qwen3 do modelo das
Fases A e B, então tokenizador, template e comportamento híbrido são os mesmos
— a comparação isola **tamanho e topologia**, não família de modelo.

| variante | onde | threads de cálculo |
| :--- | :--- | ---: |
| `motor-fase-c1` | node5, sozinho | 2 |
| `motor-fase-c4` | node5 + rank1..rank4 | 8 |

Os dois Deployments saem do mesmo molde e diferem em **exatamente duas coisas**:
a presença de `--rpc` e o `-ngl`. O lado de 4 nós tem 4× a CPU; se não ganhar
4×, a diferença é o custo de distribuir — que é o número que falta no projeto.

Detalhe que vale como prova de arquitetura: a Fase C reaproveita
[`faseA/40-ranks.yaml`](faseA/40-ranks.yaml) **sem alterar uma linha**. O
`ggml-rpc-server` não sabe de modelo nenhum, só empresta CPU e RAM.

## Previsão registrada antes de medir

Para o teste valer como teste, e não como confirmação do que já se acredita:

| | previsão | raciocínio |
| :--- | ---: | :--- |
| 4 nós, geração | ~1,8–2,2 tok/s | escala dos 4,93–5,79 tok/s medidos com 3B ativos, para 8B ativos |
| 1 nó, geração | **próximo disso, ou melhor** | sem sincronismo por camada e sem fatiar matmul em 4 |

Se o lado de 1 nó empatar ou ganhar, a conclusão é forte e desconfortável:
**distribuir só se justifica quando o modelo não cabe**, e toda a complexidade
de RPC/TP é um imposto pago pela RAM, não um ganho de velocidade. Se o lado de
4 nós ganhar com folga, o oposto. Em qualquer dos casos é o número que decide
a arquitetura da rota `simples` — e, por consequência, se um assistente em
sala de aula roda em um nó ou precisa do cluster.

# Modelos Open-Source a Testar

Seleção feita contra **RAM útil medida** (t2.large: 6,0 GiB/nó; r5.large:
14,3 GiB/nó, já descontados SO + kubelet + CNI) e contra **tamanhos reais de
GGUF** consultados no HuggingFace — não por contagem de parâmetros no papel.

## Filtro de realidade: os líderes de ranking estão fora de alcance

| Modelo | Q4 real/estimado | Nós `r5.large` necessários |
| :--- | :--- | :--- |
| Kimi K3.1 Pro (2,8T) | ~1.575 GB | ~103 |
| DeepSeek V4 Pro (1,6T) | ~900 GB | ~59 |
| GLM-5.3 (753B) | ~423 GB | ~28 |
| GLM-5.3 Flash (321B) | **199,7 GB** (medido) | ~14 |

O teto da conta é **9 instâncias**. Nenhum deles entra, nem perto — não adianta
escolher por posição em benchmark.

## A escada que cabe (tamanhos medidos no HuggingFace)

| Modelo | Tipo | Q4 | 1x r5 | 4x t2 | 4x r5 | 5x r5 |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `gemma-4-12b` | denso | 7,1 GB | sim | sim | sim | sim |
| `Devstral-Small-2-24B` | denso | 14,3 GB | justo | sim | sim | sim |
| `gemma-4-26B-A4B` | **MoE** (4B ativos) | 16,9 GB | não | sim | sim | sim |
| `Qwen3.6-35B-A3B` | **MoE** (3B ativos) | 22,1 GB | não | justo | sim | sim |
| `Llama 3.3 70B` (Q40) | denso | 40 GB | não | não | **sim** | sim |
| `gpt-oss-120b` | **MoE** (5,1B ativos) | 63,4 GB (MXFP4) | não | não | não | **sim** |

Capacidade total: 4x t2.large = ~25,8 GB · 4x r5.large = ~61,2 GB ·
5x r5.large = ~76,8 GB.

## O ponto que o plano original não tinha: MoE muda tudo em CPU

Em CPU o decode é limitado por **banda de memória**, e em MoE só os **parâmetros
ativos** são lidos por token — mas **todos** precisam estar na RAM. É exatamente
o perfil deste lab: RAM distribuída é o que temos, banda por nó é o que falta.

Com os **~8,7 GB/s** agregados medidos por nó no `r5.large`:

| Modelo | Lido por token | Estimativa |
| :--- | :--- | :--- |
| `Devstral-24B` (denso) | ~14,3 GB | **~0,6 tok/s** |
| `gemma-4-26B-A4B` (MoE) | ~2,2 GB | **~4 tok/s** |
| `Qwen3.6-35B-A3B` (MoE) | ~1,7 GB | **~5 tok/s** |
| `gpt-oss-120b` (MoE, 5 nós) | ~2,8 GB | **~3 tok/s** |

**MoE transforma ~0,8 tok/s em ~5–6 tok/s no mesmo hardware.** Os densos entram
como controle — para mostrar o custo de não ser MoE — não como candidatos.

## Densos vão ser testados, e é a medição do MoE que diz por quê

Pergunta justa: se 2 vCPU por nó é pouca força bruta e por isso a Fase A/B usou
um MoE, os densos saem da lista? **Não.** Saem do papel de *modelo grande
distribuído*, e entram em dois papéis diferentes.

A Fase B deu a régua para prever o custo deles. Em CPU, a velocidade de geração
é governada pelos parâmetros **ativos** por token, porque o gargalo é ler os
pesos ativos da memória. Medido: ~3B ativos em 4 nós dão **4,93 a 5,79 tok/s**.
Escalando por parâmetros ativos (num denso, ativo = total):

| modelo | ativos | previsão em 4x `r5.large` |
| :--- | ---: | ---: |
| `Qwen3-30B-A3B` (MoE) | 3B | **4,93–5,79 tok/s** (medido) |
| `gemma-4-12b` (denso) | 12B | ~1,2–1,4 tok/s |
| `Devstral-Small-2-24B` (denso) | 24B | ~0,6–0,7 tok/s |

São **previsões a partir de medição**, não da aritmética do plano original — e
é exatamente por serem checáveis que vale rodar. O `Devstral-Small-2-24B` já
estava no plano como baseline de 1 nó; agora ele tem um número para refutar ou
confirmar.

Os dois papéis dos densos:

1. **Prova do argumento MoE.** Hoje "MoE muda tudo em CPU" é um argumento com
   um lado medido. Rodar um denso de footprint parecido fecha a comparação.
   `gemma-4-12b` (7,1 GB) é o candidato: cabe em 1 nó *e* distribui em 4, então
   dá as duas medições com o mesmo modelo.
2. **A rota `simples` do Model Routing.** Aqui densos pequenos são a escolha
   certa, e por motivo que não é velocidade: janela de contexto grande sai
   barata num modelo pequeno, e o `llama-server` tem tool calling nativo. Um
   denso de 1,7B a 4B num nó é o que serve o assistente do n8n.

## Cobertura por engine (nem toda engine roda todo modelo)

O `distributed-llama` **só** roda o catálogo próprio, em `q40`: Llama 3.1/3.2/3.3,
DeepSeek R1 Distill e Qwen 3.x. **Não** roda Gemma, Mistral, gpt-oss nem GLM.
`llama.cpp` RPC e `prima.cpp` aceitam qualquer GGUF.

| Modelo | llama.cpp RPC | distributed-llama | prima.cpp |
| :--- | :---: | :---: | :---: |
| `Qwen3-30B-A3B` / `Qwen3.6-35B-A3B` | sim | **sim** | sim |
| `Llama 3.3 70B` | sim | **sim** | sim |
| `gemma-4-26B-A4B` | sim | não | sim |
| `gpt-oss-120b` | sim | não | sim |
| `Devstral-Small-2-24B` | sim | não | sim |

## Seleção final

1. **`Qwen3-30B-A3B` (17,0 GB em q40) — modelo de comparação entre engines.**
   É o único MoE que **as três engines rodam**, então é nele que a hipótese
   central (TP do `distributed-llama` supera o PP do `llama.cpp`?) se decide.
   Cabe até em 4x t2.large, ou seja, dá para começar sem trocar hardware.
2. **`gemma-4-26B-A4B` (16,9 GB) — segundo MoE, de outra família.** Confirma se
   o ganho de MoE é do método ou do modelo. Só `llama.cpp` RPC e `prima.cpp`.
3. **`Devstral-Small-2-24B` (14,3 GB) — controle denso.** Footprint quase igual
   ao do item 2, mas denso: isola o efeito do MoE com a RAM mantida constante.
   É também o maior modelo que cabe em **um** `r5.large`, servindo de baseline
   de nó único.
4. **`Llama 3.3 70B` (40 GB em q40) — o teste de capacidade.** Só existe com
   4x `r5.large`; é a prova de que o cluster entrega o que uma máquina só não
   entrega, e o argumento concreto para a troca de tipo.
5. **`gpt-oss-120b` (63,4 GB MXFP4) — o teto do laboratório.** Exige **5 ranks**,
   o que só o `llama.cpp` RPC permite (o `distributed-llama` exigiria 8). Fase
   dedicada: 1 master + 5 workers + 1 app = 7 + code-server = 8 instâncias.

Para a trilha de GPU, usar o **item 1** (cabe nos 2,8 GiB de VRAM? não — fica em
offload parcial) e o `gemma-4-12b` (7,1 GB, offload parcial), medindo os mesmos
prompts. Modelo que coubesse inteiro na VRAM exigiria algo em torno de 3B.

# Trilha de Controle: GPU fracionada (`g6f.large`)

O dry-run na conta mostrou que **existe uma opção com GPU dentro do teto de
`.large`**: `g6f.large`, com 2 vCPU, 8 GiB de RAM e **1/8 de uma NVIDIA L4
(~2,8 GiB de VRAM)**. Todos os outros 72 tipos acelerados testados são negados —
`g5` começa em `xlarge` e `p3` em `2xlarge`, e o documento de restrição não
menciona GPU: o bloqueio é por **tamanho**, não por família.

Isso **não muda o objeto do projeto**, que continua sendo inferência distribuída
em CPU. Mas torna obrigatória uma **linha de controle**: sem ela, o projeto
responde "qual engine de CPU é melhor" sem nunca responder "CPU valia a pena?".

- **O que medir:** os mesmos prompts e os mesmos KPIs (`TTFT`, `TPS`, latência
  E2E) num único `g6f.large`, contra o cluster distribuído de CPU.
- **Cuidado de escopo:** 2,8 GiB de VRAM **não** acomodam um 7B Q4 (4,4 GB).
  Dois cenários honestos: (a) modelo pequeno (3B Q4, ~2 GB) inteiro na VRAM;
  (b) 7B Q4 com offload **parcial** de camadas (`-ngl N`), deixando o resto nos
  8 GiB de RAM. O (b) é o comparável direto.
- **Driver: resolvido, zero trabalho.** A restrição "Amazon provided AMIs only"
  **não** barra as DLAMIs — são publicadas pela própria Amazon. O dry-run de
  `g6f.large` **+ DLAMI em conjunto** foi aprovado. Use
  **`ami-08cd9f6cf45ce3c86`** ("Deep Learning OSS Nvidia Driver AMI GPU PyTorch
  2.12, Amazon Linux 2023"): raiz de 25 GB (bem abaixo do teto de 100 GB), mesma
  família de SO do cluster, driver NVIDIA e CUDA já prontos.
- **AZ: resolvido ao fixar a subnet.** `g6f.large` não é ofertado em
  `us-east-1f` — que é onde o cluster do `shift` caiu por sorte — mas é em
  `1a`, `1b`, `1c` e `1d`, e essas quatro ofertam **todos** os tipos do plano.
  Por isso o `config@genai` fixa a subnet em `us-east-1a`: o nó de GPU pode
  ficar na **mesma subnet**, sem tráfego entre AZs. (Deixar a AZ em branco
  ainda permitiria cair em `us-east-1e`, que só oferta `t2.large`.)
- **Recomendação: rodar este nó fora do Kubernetes**, via SSH. Evita device
  plugin, evita cluster cross-AZ, e a DLAMI já traz tudo instalado.
- **Onde entra nos entregáveis:** uma coluna de referência na Matriz de Decisão
  (item 5) e uma linha obrigatória no comparativo de FinOps (item 4).

# Entregáveis Esperados

## 1. Curadoria de Ferramentas, Arquitetura e Estrutura do Repositório
- A curadoria de engines **já está fechada** em "Engines: lista final", acima — não reabrir. O que falta aqui é a estrutura de repositório e a arquitetura.
- Proponha uma estrutura de repositório limpa e reproduzível (Python com `uv`, Docker): `/benchmarks`, `/client_app`, `/n8n_workflows`, `/docs`. O **`/infra` já existe e está pronto**: a branch `genai` do repo `config`, pasta `genai/` — terraform próprio (`r5.large`, 1 master + 5 workers, volume `/models`, `LabInstanceProfile`), os cinco playbooks de base reaproveitados mais o `ansible_genai_storage.yml`, e os scripts de cluster com weave em MTU 8916 e metrics-server. Ver `genai/README.md` para o que muda em relação ao `shift/` e por quê.
- Defina a estratégia de rede (mesma AZ, Headless Services) e de armazenamento compartilhado (ex: EFS ou NFS simples entre nós) compatível com as restrições do ambiente.

## 2. Implementação Base (Infraestrutura + Cliente + n8n)
Forneça os arquivos essenciais prontos para uso:
- Manifestos Kubernetes (`StatefulSet` / `Deployment` e `Service`) para subir um cluster de 1 nó coordenador + 3 nós workers (ou seja, **4 ranks = 2²**, exigência do `distributed-llama`) para as duas engines principais (`llama.cpp` RPC e `distributed-llama`). Um pod de inferência **por nó**, com `podAntiAffinity` e `requests` de memória reais: dois ranks no mesmo nó de 2 vCPU dividem a banda de memória e invalidam a medição.
- Módulo em Python usando **LangChain / LangGraph** consumindo o endpoint OpenAI-compatible com um fluxo padronizado (extração estruturada em JSON + resumo analítico), exposto também via API/Webhook para ser acionado pelo n8n.
- Arquitetura e JSON base (ou passo a passo detalhado dos nós) de **workflows no n8n** cobrindo: (a) disparo em lote do benchmark + consolidação em relatório executivo, (b) roteamento inteligente por complexidade (*Model Routing*) e (c) tratamento de falhas com *Error Trigger* + *fallback* e etapa de *Human-in-the-Loop*.

### Decidido: JSON no repositório, importado por CLI — não passo a passo na UI

A imagem do n8n tem `n8n import:workflow` (confirmado em `n8n --help` na 2.50.3),
então os fluxos entram versionados:

```bash
kubectl -n llm exec deploy/n8n -c n8n -- \
  n8n import:workflow --separate --input=/models/n8n/fluxos/
```

A razão é o ciclo de vida do lab. Fluxo montado na UI vive no SQLite em
`/models/n8n` — sobrevive a restart de pod, mas **morre no `destruir.sh`**, e
aí cada aula recomeça clicando. JSON no repositório sobrevive a tudo e entra
no `aplicar.sh`.

Ressalva: o JSON do n8n carrega `typeVersion` por nó e é sensível a versão.
Os fluxos serão gerados contra a **2.50.3**, que é a imagem fixada no
[`fase2/30-n8n.yaml`](fase2/30-n8n.yaml), e um upgrade de imagem pede
reconferência. O passo a passo na UI entra como **apêndice** do material de
aula — lá o objetivo é o aluno entender os nós, não reproduzir o ambiente.

## 3. Plano de Testes e Cenários de Stress
Crie um roteiro reproduzível cobrindo:
- **Baseline vs. Distribuído:** Modelo menor em 1 nó vs. modelo maior distribuído em 2 e 4 nós.
- **Escalabilidade de Contexto:** Prompts de 512, 2.048 e 4.096 tokens (impacto no *Time to First Token*).
- **Teste de Caos / Resiliência:** Derrubar 1 pod worker durante a geração de tokens e medir o comportamento no LangGraph e o acionamento do *Error Trigger* / *fallback* no n8n.
- **Concorrência:** 1, 2 e 4 requisições simultâneas.

### Estado deste roteiro em 29/11/2026

| cenário | estado |
| :--- | :--- |
| Distribuído 4 nós, PP e TP | **medido** (Fases A e B) |
| Escalabilidade de contexto | **medido** em ~46, 2.040 e 7.959 tokens |
| Baseline de 1 nó | **medido** (Fases C e E) — e inverteu a expectativa |
| Concorrência | **medido** (Fases D e G), com duas correções de método |
| Densos (`gemma-4-12b`) | **medido** (Fase E) — distribuir é **pior** |
| Modelo pequeno (4B e 1,7B) | **medido** (Fase F) |
| Réplicas, uma por nó | **medido** (Fase G) — virou a recomendação da aula |
| Modelo que só roda distribuído | **medido** (Fase H) — `gpt-oss-120b`, 6 ranks |
| Rede / crédito de burst | **medido** ([`rede.sh`](rede.sh)): sem estouro |
| Distribuído em 2 nós | **não será feito** — a curva 1 → 4 já respondeu (Fases C e E) |
| Qualidade das respostas | não feito — [Fase I](PLANO.md) |
| Cache de prefixo | **medido** ([Fase J](faseJ/README.md)) — o teto é `prefixos × réplicas`, e replicar fragmenta o cache |
| Caos / resiliência | não feito — [Fase N](PLANO.md) |
| Custo por 1M tokens / GPU | não feito — [Fase M](PLANO.md), parte bloqueada |

A concorrência subiu de prioridade por causa da medição de CPU: em PP cada rank
fica em ~0,4 núcleo, ou seja, há CPU ociosa de sobra para atender requisições
simultâneas — que é o que um pipeline faz bem. **Isso foi medido e a hipótese
caiu**: o PP distribuído ganha 14% de vazão com slots, não "2 a 3×", e a
resposta para sala de aula não é nenhuma das duas engines — é replicar um
modelo pequeno (Fase G, 23,48 tok/s agregados). Ver
[Fase D](faseD/README.md) e [Fase G](faseG/README.md).

O harness é o [`medir.sh`](medir.sh), com duas defesas que a primeira rodada
não tinha: **nonce** contra cache de prefixo e `prompt_tokens` lido do motor.
A consolidação em CSV/Markdown pedida no item 4 ainda não existe.

Duas correções ao roteiro original, vindas da medição:

1. **Os tamanhos de contexto do plano são pequenos demais para separar as
   engines.** Em 512 ou 2.048 tokens a diferença de prefill entre PP e TP é de
   poucos pontos percentuais. O que separa é a **degradação da geração** com
   contexto, e ela só aparece de 2.000 tokens para cima.
2. **"Impacto no TTFT" não é o indicador mais importante do contexto longo.**
   O prefill se paga uma vez; a queda de tok/s vale para cada token da resposta.

## 4. Indicadores de Qualidade e Métricas (KPIs)

### Linha de base medida (28/11/2026) — `Qwen3-30B-A3B` 4 bits, 4x `r5.large`

Todo número abaixo com nonce anti-cache, `temperature=0`, raciocínio desligado,
`prompt_tokens` contado pelo motor, pelo caminho n8n → LangGraph → `motor:8080`.

| KPI | PP (`llama.cpp` RPC) | TP (`distributed-llama`) |
| :--- | ---: | ---: |
| TPS, prompt ~46 tokens | 4,01 tok/s | **5,79 tok/s** |
| TPS, prompt 2.040 tokens | 1,91 tok/s | **4,93 tok/s** |
| TTFT, prompt ~46 tokens | 7,6 s | **5,0 s** |
| TTFT, prompt 2.040 tokens | **227,9 s** | 239,2 s |
| prefill por token, ~46 | 162 ms | **111 ms** |
| prefill por token, 2.040 | **111 ms** | 118 ms |
| RAM por nó de inferência | 4,4–4,9 GiB | 4,3 GiB (worker) / 9,2 GiB (root) |
| RAM somada | 17,6 GiB | 19,7 GiB |
| CPU por nó em inferência | 0,25–1,23 núcleo | 1,61–1,97 núcleo |
| Máquinas ocupadas | 5 | 4 |

Leituras diretas destes números, para a matriz de decisão:

- **Nenhum cenário medido favorece PP** — verdade em 28/11, e **falsa hoje**.
  Com os dados daquele dia TP ganhava geração nos dois tamanhos, empatava
  prefill e usava uma máquina menos. Três medições posteriores abriram cenários
  em que o PP ganha, e nenhuma delas é de velocidade: **alcance** (o
  `gpt-oss-120b` de 59,03 GiB só roda em 6 ranks, e o `distributed-llama` exige
  2^n nós — Fase H), **fila justa sob carga** (pior TTFT de 23,8 s contra
  58,9 s, porque o `llama-server` tem slots e o `dllama-api` não — Fase D) e
  **prefill a partir de ~2k tokens** (129 contra 178 ms/token em 8k). A leitura
  correta não é "TP ganha", é **"TP é mais rápido; PP alcança mais longe e
  distribui melhor a espera"**.
- **A ocupação de CPU explica o resto.** PP deixa cada rank em ~0,4 núcleo
  porque o token atravessa os nós em sequência; TP mantém ~1,9. É o mesmo
  hardware entregando 4× mais trabalho útil.
- **O gargalo prático não é tok/s, é prefill.** 2.040 tokens custam ~4 min
  antes do primeiro token nas duas engines. Para RAG, isso domina a
  experiência, e nenhuma escolha de paralelismo resolve — só prompt menor,
  cache de prefixo ou modelo menor.

### Suíte completa (ainda a fazer)

Script Python para consolidar em CSV/Markdown avaliando:
- **Performance:** `TTFT` (Time to First Token), `TPS` (Tokens/s) e `Latência E2E`.
- **Infraestrutura:** Consumo de RAM por nó (equilíbrio do particionamento), uso de CPU (%) e tráfego de rede entre nós.
- **Qualidade:** Taxa de sucesso em *Structured Output* (JSON válido), taxa de erros HTTP/Timeouts e determinismo (`temperature=0`).
- **Visão Executiva / FinOps:** Custo estimado por 1 milhão de tokens e tabela comparativa de viabilidade (custo de múltiplos nós CPU vs. viabilidade prática de latência). **Linha obrigatória:** o mesmo custo/1M tokens para `1x g6f.large` (GPU fracionada), que é a referência contra a qual o cluster de CPU tem de se justificar. Os preços on-demand precisam vir da calculadora da AWS: a `pricing:GetProducts` é negada pela policy do lab.

## 5. Matriz de Decisão Final

**Fechada em 29/11/2026, com oito fases medidas.** Ela não fechou do jeito que
a pergunta original supunha. A pergunta era "qual das duas engines de
inferência distribuída ganha"; a resposta é que **em quatro dos cinco cenários
a escolha certa não é escolher entre elas**:

| cenário | escolha | o número que decide | fase |
| :--- | :--- | :--- | :--- |
| modelo que **cabe** em um nó | **um nó, sem distribuir** | distribuir é neutro no melhor caso (`Qwen3-8B`, +5 a 9%) e **−29%** no pior (`gemma-4-12B`) | [C](faseC/README.md), [E](faseE/README.md) |
| **muitos usuários** (aula) | **réplicas de modelo pequeno** | 23,48 tok/s agregados contra 3,75 do melhor 30B distribuído; pior TTFT de 1,9 s contra 58,9 s | [G](faseG/README.md) |
| um usuário, **contexto longo** | **TP** (`distributed-llama`) | 3,9× a geração do PP em 8k (2,75 contra 0,71 tok/s), e a vantagem **cresce** com o contexto | [B](faseB/README.md) |
| modelo que não cabe em 1 nó mas cabe em 4 | **TP** | 5,79 contra 4,01 tok/s, com uma máquina menos | [A](faseA/README.md), [B](faseB/README.md) |
| modelo que **não cabe em 4 nós** | **PP** (`llama.cpp` RPC) | única engine possível: aceita 5 e 6 ranks, enquanto o `distributed-llama` exige 2^n e 8 nós estouram o teto da conta | [H](faseH/README.md) |

**A inversão que nenhuma medição de velocidade mostraria:** a engine que perdeu
a comparação da Fase B em todos os tamanhos é a única que roda o maior modelo
do plano. TP ganha em velocidade, **PP ganha em alcance** — e alcance é o que
justifica a existência do cluster.

### Os pesos pedidos no plano original, preenchidos com medição

A tabela de pesos era para "embasar a decisão técnica e executiva". Preenchida,
ela mostra por que a decisão não saiu de um único número:

| critério | PP (`llama.cpp` RPC) | TP (`distributed-llama`) | como foi medido |
| :--- | :--- | :--- | :--- |
| Velocidade em CPU, 1 usuário | 4,01 tok/s | **5,79** | Fases A e B, prompt curto |
| Velocidade com contexto de 8k | 0,71 | **2,75** | bateria de 28/11 |
| Prefill em 8k | **129 ms/tok** | 178 | idem |
| Comportamento sob carga | **pior TTFT 23,8 s** | 58,9 s | Fase D |
| Vazão agregada, 4 simultâneas | 3,41 | **3,75** | Fase D |
| Alcance (tamanho máximo de modelo) | **qualquer nº de ranks** | só 2^n | Fase H |
| Facilidade de deploy no k8s | **um Deployment por rank, imagem oficial** | binário próprio, nós fixos no argumento | Fases A e B |
| Maturidade da API OpenAI-compatible | **completa** (`/v1/chat/completions`, slots, `usage`) | parcial: sem slots, laço de `accept` serial | Fase D |
| Integração com n8n / LangGraph | **direta** | direta, mas sem `usage.prompt_tokens` confiável | fase2 |
| Tolerância a falhas | não medida — [Fase N](PLANO.md) | não medida | — |
| Interruptor de raciocínio | **portável** | não portável | Fase B |

**Nenhuma linha de "tolerância a falhas" foi inventada para completar a
tabela.** Ela fica vazia até a Fase N medir, porque um peso chutado contamina a
decisão inteira com a aparência de ter sido medido.

# Resultados da bateria de 28/11: contexto, concorrência e 1 nó contra 4

Tudo medido pela fila ([`fila/`](fila)), com nonce anti-cache, aquecimento
explícito e `prompt_tokens` lido do motor. Consolidação em
`fila/resultados.csv` e `fila/resultados.md`.

## Primeiro, o controle: a janela não é confundimento

A Fase C usa janela de 16k, e as medidas de 2.040 tokens das Fases A e B foram
tiradas com 4k. Antes de comparar, medi o mesmo prompt nas duas janelas:

| Fase A, prompt de ~2.035 tokens | prefill | geração |
| :--- | ---: | ---: |
| janela de 4.096 | 111 ms/token | 1,91 tok/s |
| janela de 16.384 | **100 ms/token** | **2,03 tok/s** |

A janela maior é, se algo, marginalmente **mais rápida**. Então não contamina
nada, e as comparações entre fases com janelas diferentes valem. Valeu medir:
eu tinha chegado a ler os dados ao contrário e quase publiquei que a janela
custava 31% de geração.

## Contexto de 8k: a vantagem do TP cresce, não encolhe

| prompt | PP (`llama.cpp` RPC) | TP (`distributed-llama`) | vantagem TP |
| :--- | ---: | ---: | ---: |
| ~46 tokens | 4,01 tok/s | 5,79 tok/s | 1,44× |
| 2.040 tokens | 2,03 tok/s | 4,93 tok/s | 2,4× |
| **7.959 tokens** | **0,71 tok/s** | **2,75 tok/s** | **3,9×** |

| prefill por token | PP | TP |
| :--- | ---: | ---: |
| ~46 tokens | 162 ms | 111 ms |
| 2.035 tokens | 100 ms | 118 ms |
| 7.959 tokens | **129 ms** | 178 ms |

Duas correções a leituras minhas anteriores:

1. Eu havia escrito que "a curva do TP também desaba" e tratado isso como
   empate. Desaba (5,79 → 2,75, −53%), mas a do PP **despenca** (4,01 → 0,71,
   −82%). A vantagem relativa do TP **cresce monotonicamente** com o contexto.
   Para RAG, a conclusão da Fase B não só se mantém, se reforça.
2. No prefill o PP vira melhor a partir de ~2k e abre vantagem em 8k (129
   contra 178 ms/token). O lote do `llama.cpp` amortiza, o do `dllama` não.

E um número que decide a viabilidade de RAG aqui, independente de engine:
**7.959 tokens custam de 17 a 24 minutos até o primeiro token.** Nenhuma
escolha de paralelismo resolve isso.

## Concorrência: minha previsão errou o mecanismo e acertou o veredito

Previsão registrada: vazão agregada plana em TP, crescente em PP "talvez 2-3×"
por causa do continuous batching. Em PP distribuído **o batching não
multiplicou nada**: a vazão agregada ficou fixa em ~4,7 tok/s.

> ⚠️ **Correção de 28/11, à noite.** Eu havia escrito aqui que "`-np 4` ficou
> igual a `-np 1`" e usado isso como evidência de que o batching não funciona.
> **Nunca houve uma execução com um slot.** A tarefa `20-concorrencia-pp-1slot`
> usou o `motor-fase-a`, que não passa `-np` — e o build b12818 do
> `llama-server` **já sobe com quatro slots por padrão**. Conferido no próprio
> motor, lendo a linha de inicialização dos dois Deployments da Fase F:
>
> ```
> sem -np :  n_slots = 4, n_ctx_slot = 16384, kv_unified = 'true'
> com -np 4:  n_slots = 4, n_ctx_slot =  4096, kv_unified = 'false'
> ```
>
> Ou seja, as duas tarefas mediram a MESMA contagem de slots; a única
> diferença real era o arranjo do KV (unificado de 16k contra quatro fatias de
> 4k). "Igual a `-np 1`" era comparar uma configuração consigo mesma.
>
> Com o controle de verdade medido (tarefas `65` e `66`, `-np 1` explícito), o
> efeito dos slots aparece — e é menor do que eu disse nas duas versões
> anteriores desta seção. Ver a tabela única abaixo.
>
> Nota de arqueologia: o nome do log `63-concorrencia-17b-1slot` ficou errado
> pela mesma razão e foi mantido como está, porque renomear log de medição
> apaga rastro.

> ⚠️ **Segunda correção, mesma noite: a métrica de vazão agregada estava
> errada.** Eu somava os `tps` por requisição. Esse número exclui o tempo que
> a requisição passou na fila, então somá-lo **infla a vazão** — some quatro
> requisições que nunca correram juntas e você "mede" paralelismo que não
> houve. Daí saíram os "~4,7 tok/s" do PP e os "13,04" da Fase F.
>
> A métrica honesta é **tokens entregues ÷ relógio**, com relógio = instante
> em que a última requisição terminou. Recalculei assim **todas** as corridas,
> a partir dos logs originais. É o que está na tabela abaixo, e é a única
> tabela de concorrência deste documento que vale.

### A tabela única, com 4 requisições simultâneas

Vazão = tokens entregues ÷ relógio até a última terminar. Todas as corridas
recalculadas do mesmo jeito, a partir dos logs originais:

| configuração | slots | **vazão agregada** | por requisição | **pior TTFT** |
| :--- | ---: | ---: | ---: | ---: |
| `Qwen3-1,7B`, 1 nó | 4 | **9,03 tok/s** | 3,26 | **6,4 s** |
| `Qwen3-1,7B`, 1 nó | 4 fatiado | 8,95 | 3,23 | 6,2 s |
| `Qwen3-1,7B`, 1 nó | **1** | 6,09 | 7,63 | 25,4 s |
| `Qwen3-30B-A3B` TP (`dllama`) | — | **3,75** | 5,52 | **58,9 s** |
| `Qwen3-30B-A3B` PP, 4 nós | 4 | 3,36 | 1,17 | 23,8 s |
| `Qwen3-30B-A3B` PP, 4 nós | 4 (default) | 3,41 | 1,32 | 25,2 s |
| `Qwen3-30B-A3B` PP, 4 nós | **1** | 2,96 | 4,31 | 65,5 s |

Três leituras, e duas delas corrigem o que estava publicado aqui:

1. **Os slots compram vazão, mas pouca.** Em um nó, +48% (6,09 → 9,03). Em PP
   distribuído, **+14%** (2,96 → 3,41). A previsão original de "2 a 3×" pelo
   continuous batching estava errada, e a correção anterior — "em um nó o
   batching multiplica 1,7×" — também, por causa da métrica.
2. **O que os slots compram de verdade é justiça.** Em um nó o pior TTFT cai
   de 25,4 s para 6,4 s; em PP, de 65,5 s para 23,8 s. É a diferença entre
   "todos esperam um pouco" e "o último espera um minuto". Para trinta alunos,
   é essa coluna que decide, não a vazão.
3. **A vazão agregada do TP é a MAIOR entre as configurações de 30B** — 3,75
   contra 3,36–3,41 do PP. Isto **inverte** o que eu havia escrito ("para sala
   de aula, PP ganha, por fila justa e maior vazão agregada"). PP ganha **só**
   pela fila justa: pior TTFT de 23,8 s contra 58,9 s. Em vazão, o TP ganha de
   pouco, e com 30 alunos sua fila FIFO fica impraticável de qualquer forma.

E um achado que não é correção, é consequência: **com `-np 1`, o PP se comporta
exatamente como o TP** — velocidade cheia por requisição, fila FIFO, pior TTFT
de 65,5 s contra 58,9 s. Ou seja, a diferença de comportamento entre as duas
engines sob carga **não é pipeline contra tensor**: é **ter slots contra não
ter**. O `dllama-api` não tem o mecanismo; o `llama-server` tem e vem ligado.
Isso reescreve a razão da recomendação, mantendo a recomendação.

Então a matriz de decisão tem três linhas, e nenhuma engine ganha todas:

| cenário | engine | por quê |
| :--- | :--- | :--- |
| um usuário, contexto longo (RAG) | **TP** (`distributed-llama`) | 3,9× a geração do PP em 8k |
| muitos usuários simultâneos (aula) | **nenhuma das duas: réplicas** (Fase G) | 23,48 tok/s agregados contra 3,4 do PP e 3,75 do TP, com velocidade cheia por aluno |
| muitos usuários, se o modelo tiver de ser o de 30B | **PP** (`llama.cpp` RPC) | pior TTFT de 23,8 s contra 58,9 s — **não** por vazão, que é 3,4 contra 3,75 a favor do TP |
| modelo que não cabe em 4 nós (`gpt-oss-120b`) | **PP** | é a única que roda em 5 nós |

A linha da aula merece a ressalva: o que o PP tem e o TP não é **slot**, não
pipeline. Se o `dllama-api` ganhasse uma fila de slots, essa linha mudaria.

## 1 nó contra 4 nós: distribuir só vale quando o modelo não cabe

Detalhe em [`faseC/README.md`](faseC/README.md). `Qwen3-8B` denso, mesmo
modelo nas duas topologias:

| | 1 nó | 4 nós | |
| :--- | ---: | ---: | :--- |
| geração, prompt curto | 1,90 tok/s | 2,00 tok/s | +5,3% |
| geração, 2.038 tokens | 1,32 tok/s | 1,44 tok/s | +9,1% |
| prefill, prompt curto | **183 ms/token** | 251 ms/token | 4 nós pior |

**Quatro vezes a CPU compra de 5 a 9% de geração, e piora o prefill.** A
previsão registrada antes de medir acertou a faixa. Isso não contradiz as Fases
A e B — lá o modelo de 17,0 GiB não cabia nos 14,3 GiB de um nó, então
distribuir era a única opção, não a mais rápida. O erro seria generalizar o
ganho de "4 nós" para casos em que há escolha.

## O argumento MoE, com três pontos de medição

Prompt longo (~1,8–2,0 mil tokens; o tokenizador do gemma produz menos tokens
para o mesmo texto), mesma janela de 16k:

| modelo | ativos | arquivo | topologia | geração |
| :--- | ---: | ---: | :--- | ---: |
| `Qwen3-30B-A3B` | 3B | 17,0 GiB | 4 nós | **2,03 tok/s** |
| `Qwen3-8B` | 8B | 4,68 GiB | 4 nós | 1,44 tok/s |
| `Qwen3-8B` | 8B | 4,68 GiB | 1 nó | 1,32 tok/s |
| `gemma-4-12B` | 12B | 6,50 GiB | 1 nó | 1,08 tok/s |

O MoE de 30B é **1,4× mais rápido que o denso de 8B e 1,9× que o de 12B**,
ocupando 2,6 a 3,6× mais disco. "MoE muda tudo em CPU" deixou de ser
aritmética.

### A régua de parâmetros ativos acertou na casa decimal

Previsão registrada **antes** de medir o gemma, escalando os 1,90 tok/s do
`Qwen3-8B` em 1 nó por parâmetros ativos (8B → 12B): **~1,25 tok/s**.
Medido: **1,26** (1,26 / 1,26 / 1,25 em três execuções).

Isso promove a régua de heurística a instrumento de planejamento: dá para
prever o custo de um modelo antes de baixar 60 GB.

### E o gemma em 4 nós é PIOR que em 1 nó

| `gemma-4-12B` | 1 nó | 4 nós | |
| :--- | ---: | ---: | :--- |
| geração, prompt curto (49 tok) | **1,26 tok/s** | 0,90 tok/s | **−29%** |
| geração, 1.774 tokens | **1,08 tok/s** | 0,80 tok/s | **−26%** |
| prefill, prompt curto | **318 ms/token** | 400 ms/token | 4 nós pior |
| prefill, 1.774 tokens | **311 ms/token** | 413 ms/token | 4 nós pior |
| TTFT, 1.774 tokens | **9 min 11 s** | 12 min 12 s | 4 nós pior |

Os dois lados fecharam: **nenhuma das quatro medidas melhora ao distribuir.**
Na Fase C o `Qwen3-8B` em 4 nós ganhava 5 a 9% na geração e só perdia no
prefill; o `gemma-4-12B` perde nos dois, em prompt curto e em prompt longo.
Então a conclusão da Fase C não só se mantém, endurece: distribuir um modelo
que cabe não é neutro, é **negativo**, e o quanto depende do modelo.

## Fase F — o degrau de baixo da escada

A Fase C decidiu **onde** a rota `simples` do Model Routing roda: em 1 nó.
Falta o **tamanho**. Os 1,90 tok/s do `Qwen3-8B` em um nó são uma palavra a
cada meio segundo — legível, longe de conversa. Descendo a escada de parâmetros
ativos a velocidade tem que subir, e a régua agora é instrumento de
planejamento, não palpite.

Previsão registrada **antes** de medir, escalando os 1,90 tok/s por ativos:

| modelo | ativos | arquivo (Q4_K_M) | previsão |
| :--- | ---: | ---: | ---: |
| `Qwen3-8B` (Fase C) | 8B | 4,68 GiB | — medido: 1,90 tok/s |
| `Qwen3-4B` | 4B | 2,33 GiB | **~3,8 tok/s** |
| `Qwen3-1,7B` | 1,7B | 1,03 GiB | **~8,9 tok/s** |

Onde esta previsão pode falhar, dito antes do resultado: no gemma a régua
subiu de 8B para 12B e acertou na casa decimal, mas **aqui ela extrapola para
baixo por um fator de 4,7**. Em modelo pequeno o custo fixo por token
(amostragem, HTTP, tokenizador) deixa de ser desprezível diante do matmul,
então o medido deve ficar *abaixo* da previsão. Se ficar acima, a régua
subestima algo e precisa de revisão.

Os dois em **Q4_K_M**, o mesmo quant da Fase C, de propósito: trocar o quant
trocaria os bytes por peso, e em CPU é a banda de memória que manda. O
repositório oficial `Qwen/Qwen3-1.7B-GGUF` só publica Q8_0 (1,8 GB em vez de
1,03 GiB), por isso o 1,7B vem do `unsloth`.

### Medido

| modelo | ativos | previsto | **medido, curto** | erro | prefill | TTFT |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `Qwen3-8B` | 8B | — | 1,90 tok/s | — | 183 ms/tok | 8,4 s |
| `Qwen3-4B` | 4B | ~3,8 | **3,44 tok/s** | −9% | 97 ms/tok | 4,3 s |
| `Qwen3-1,7B` | 1,7B | ~8,9 | **7,58 tok/s** | −15% | 40 ms/tok | **1,8 s** |

Execuções individuais:

```
4B    curto  tps 3.47 / 3.40 / 3.45      ttft 4.51 / 3.90 / 4.63 s
4B    longo  tps 1.88 / 1.92             ttft 188.19 / 188.77 s   (2.039 tok)
1,7B  curto  tps 7.61 / 7.62 / 7.51      ttft 1.71 / 1.76 / 1.97 s
1,7B  longo  tps 4.10 / 4.18             ttft 73.58 / 73.71 s     (2.039 tok)
```

**A régua errou 9% e 15%, as duas vezes para baixo** — a direção que ficou
registrada antes de medir. Ela degrada ao extrapolar, mas de forma previsível,
o que é o que se pede de um instrumento de planejamento.

O **prefill**, por outro lado, segue parâmetros ativos quase exatamente:
183 → 97 ms/token para metade dos parâmetros (fator 1,89), e 97 → 40 para
2,35× menos (fator 2,4). Prefill é matmul puro sobre o prompt; geração carrega
custo fixo por token que não encolhe com o modelo. É essa diferença que faz a
régua errar para baixo na geração e acertar no prefill.

### O contexto cobra mais caro do modelo pequeno

| modelo | geração, curto | geração, ~2.000 tok | queda |
| :--- | ---: | ---: | ---: |
| `gemma-4-12B` | 1,26 | 1,08 | −14% |
| `Qwen3-8B` | 1,90 | 1,32 | −31% |
| `Qwen3-4B` | 3,44 | 1,90 | **−45%** |
| `Qwen3-1,7B` | 7,58 | 4,14 | **−45%** |

Parece contraintuitivo e tem mecanismo plausível: o custo de atender a 2.000
tokens de KV por token gerado **não encolhe junto com os parâmetros** na mesma
proporção, então quanto menor o modelo, maior a fração do tempo que é atenção
sobre contexto em vez de matmul de pesos. **Não isolado** — isolar exigiria
variar a janela com o modelo fixo e medir atenção separada do resto.

A consequência prática é direta: o ganho de descer a escada **só se realiza em
prompt curto**. Em 2.000 tokens o 4B (1,90) empata com o 8B em prompt curto, e
a vantagem que justificava a troca desaparece.

Manifestos em `faseF/`, tarefas `60` a `64` da fila.

## Concorrência em UM nó, com o controle de um slot

O mesmo `concorrencia.sh`, no `Qwen3-1,7B` em um nó, sem RPC. Vazão = tokens
÷ relógio (ver a correção de métrica na seção anterior):

| simultâneas | 4 slots: agregado | 1 slot: agregado | pior TTFT, 4 slots | pior TTFT, 1 slot |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 6,26 | 5,79 | 1,5 s | 1,7 s |
| 2 | 6,74 | 6,44 | 3,5 s | 12,0 s |
| 4 | **9,03** | 6,09 | **6,4 s** | 25,4 s |

Com um slot, a velocidade **por requisição** fica cheia (7,5 a 7,8 tok/s nas
quatro) e os TTFT saem em 1,8 · 9,5 · 17,9 · 25,5 s — fila FIFO pura. Com
quatro slots, cada uma cai para ~3,3 tok/s e todas começam em ~6 s.

A previsão registrada antes de medir dizia "agregado entre 10 e 20 tok/s se o
batching amortizar, ou ~7,6 se o gargalo forem os 2 vCPU". **Saiu 9,03: entre
as duas.** O lote amortiza a leitura dos pesos, mas não o suficiente para
chegar perto do dobro — os 2 vCPU limitam.

Para a aula, a conta honesta: **quatro alunos simultâneos recebem ~3,3 tok/s
cada, ou seja, 300 tokens em 1 min 37 s, com primeira palavra em ~6 s.** Além
de quatro, enfileira — não medido. E o ganho de vazão de distribuir a carga
entre vários nós de 1,7B (em vez de mais slots num nó) é o próximo degrau
óbvio, porque aí cada nó tem seus próprios 2 vCPU e sua própria banda.

Duas coisas ficam **não explicadas**:

1. O ganho não é monótono em eficiência: de 1 para 2 simultâneas o agregado
   sobe 8%, e de 2 para 4 sobe 34%.
2. O arranjo do KV (unificado de 16k contra quatro fatias de 4k) não mudou
   nada mensurável — informação útil: dá para usar a janela inteira em cada
   slot sem pagar em vazão.

## Fase G — réplicas, e a resposta para sala de aula muda

Quatro cópias do `Qwen3-1,7B`, uma por nó (`node1`, `node2`, `node3`, `node5`),
atrás do mesmo Service `motor`. Sem RPC, sem sincronismo: cada nó atende um
aluno inteiro com os seus 2 vCPU. Vazão = tokens ÷ relógio, a mesma métrica
da tabela única.

| simultâneas | **vazão agregada** | por requisição | pior TTFT |
| ---: | ---: | ---: | ---: |
| 1 | 6,68 tok/s | 8,07 | 1,5 s |
| 2 | 12,54 | 8,05 | 1,7 s |
| **4** | **23,48** | 7,6 a 9,8 | **1,9 s** |
| 8 | 19,89 | 2,6 a 9,8 | 4,9 s |

**A previsão registrada antes de medir acertou as três colunas:** "agregado
~22 a 25 tok/s, ~7,5 tok/s por requisição, pior TTFT ~2 s". Saiu 23,48 / 7,6 a
9,8 / 1,9 s.

Até quatro simultâneas o escalonamento é **quase linear** (6,68 → 12,54 →
23,48), porque cada requisição cai num nó diferente e ninguém divide nada. Em
oito, duas requisições por nó, a vazão **cai** para 19,89 e a velocidade
individual despenca para 2,6 a 5,1 tok/s — é o mesmo teto de 2 vCPU que a
Fase F encontrou, agora com o custo extra de trocar de contexto.

### A comparação que decide a aula

Quatro alunos simultâneos, nas quatro configurações medidas:

| configuração | vazão agregada | por aluno | pior TTFT | 300 tokens em |
| :--- | ---: | ---: | ---: | ---: |
| **4 réplicas `Qwen3-1,7B`** | **23,48 tok/s** | **7,6–9,8** | **1,9 s** | **41 s** |
| 1 nó `Qwen3-1,7B`, 4 slots | 9,03 | 3,26 | 6,4 s | 1 min 38 s |
| `Qwen3-30B-A3B` TP, 4 nós | 3,75 | 5,52 | 58,9 s | 1 min 53 s (o último) |
| `Qwen3-30B-A3B` PP, 4 nós | 3,41 | 1,32 | 25,2 s | 4 min 14 s |

**Réplicas entregam 6,9× a vazão do melhor 30B distribuído, e cada aluno roda
à velocidade cheia.** Com quatro alunos simultâneos a espera é a MESMA de um
aluno sozinho — 41 s para 300 tokens, os mesmos +24 s sobre um comercial de
raciocínio da tabela de relógio.

Então a recomendação para aula muda, e esta é a terceira versão dela nesta
noite: não é PP distribuído, é **réplicas do modelo pequeno**. O preço não é
velocidade, é **qualidade** — `Qwen3-1,7B` não é `Qwen3-30B-A3B`, e essa é a
medida que falta no plano.

Nota lateral, não isolada: a requisição única nos nós `1`/`2`/`3` deu 8,07
tok/s contra 7,49–7,62 medidos no `node5` na Fase F. O `node5` também hospeda
n8n, LangGraph e Prometheus. Diferença de ~6%, compatível com vizinhança
barulhenta, mas medida de passagem e não controlada.

## Fase H — `gpt-oss-120b`: 120B rodando em seis máquinas de 2 vCPU

**Roda.** 59,03 GiB de pesos, 6 ranks de `ggml-rpc-server`, coordenador no
`node6`. Download em **7 min 53 s** (~128 MB/s do HuggingFace para EBS).

| | previsto | **medido** |
| :--- | ---: | ---: |
| geração, prompt curto | 1,8 a 2,0 tok/s | **1,94 tok/s** |
| geração, 1.818 tokens | — | 1,61 tok/s |
| prefill, 1.818 tokens | 250 a 350 ms/tok | 378 ms/tok |
| prefill, prompt curto | 250 a 350 ms/tok | **576 a 959 ms/tok** |
| TTFT, prompt curto (98 tok) | 15 a 20 s | **56 a 94 s** |

Execuções com o motor já carregado:

```
curto (98 tok)   tps 1.95 / 1.92 / 1.94    ttft 56.47 / 93.95 / 59.25 s
longo (1.818)    tps 1.61                   ttft 688.04 s
```

**A régua de parâmetros ativos acertou a geração pela quarta vez**, agora num
salto de 3B para 5,1B ativos e com dois ranks extras de pipeline: previu 1,8 a
2,0 e saiu 1,94. Ela já acertou o gemma (1,25 previsto, 1,26 medido), errou 9%
no `Qwen3-4B` e 15% no `1,7B`, sempre para baixo, e agora acerta no topo da
escala.

**Mas eu errei o TTFT por um fator de 3 a 5**, e as duas razões são
instrutivas:

1. Eu previ 250–350 ms/token de prefill a partir dos números do 30B em prompt
   longo, esquecendo que o prefill por token é **pior** em prompt curto em
   todas as fases (no 30B em PP: 162 ms/tok a 46 tokens contra 100 a 2.035).
   No gpt-oss a diferença é maior ainda: 576–959 contra 378.
2. **O tokenizador do gpt-oss produz 98 tokens** para o mesmo texto que rende
   45–52 nos modelos Qwen. Metade do "erro" de TTFT é prompt duas vezes maior
   em tokens, não prefill mais lento.

### A variância do prefill não está explicada

Em todas as fases anteriores o prefill repetia dentro de poucos por cento.
Aqui saiu **576, 611 e 959 ms/token** na mesma configuração — 66% de variação
— enquanto a geração ficou cravada em 1,92–1,95. Duas suspeitas, nenhuma
isolada:

- o `node6` hospeda o coordenador **e** o `rank6`, dividindo 2 vCPU; o
  prefill é a fase que mais carrega o coordenador (tokenizar, montar o lote).
- jitter de sincronismo entre seis ranks, que é o dobro do que as outras fases
  tinham.

Isolar exigiria um sétimo nó para separar coordenador de rank — fora do teto
de 9 instâncias da conta.

### Seis ranks não era cautela, era necessidade

| rank | nó | RAM |
| :--- | :--- | ---: |
| `rank1` | `node1` | **11.777 Mi** |
| `rank2` | `node2` | 10.119 Mi |
| `rank3` | `node3` | 10.119 Mi |
| `rank4` | `node4` | 10.124 Mi |
| `rank5` | `node5` | 10.119 Mi |
| `rank6` | `node6` | 8.940 Mi |

Total ~61,9 GiB. O `llama.cpp` distribui pela memória livre reportada e deu
**1,7 GiB mais ao `rank1`** que aos do meio. Com cinco ranks a média seria
12,4 GiB contra o limite de 12 GiB do manifesto — e, com esse desequilíbrio,
o rank mais carregado estouraria. O OOM que a decisão de usar seis ranks
queria evitar era real, não hipotético.

Os ranks ficaram em ~300 m de CPU de 2 núcleos disponíveis. É a mesma
ociosidade da Fase A: em pipeline o token espera o rank mais lento e o resto
fica parado. **Com 120B de pesos e 12 vCPU somados, o gargalo continua sendo
banda de memória, não cálculo.**

### O que esta fase decide

O maior modelo do plano **roda em uma engine só**. O `distributed-llama` exige
2^n nós; 59,03 GiB precisam de 5 no mínimo e o próximo 2^n é 8, que estoura o
teto de 9 instâncias da conta. No topo da escala a escolha de engine deixa de
ser preferência e passa a ser **requisito** — e esse é um resultado de
arquitetura, não de velocidade.

Ressalva registrada: esta fase **não é comparável token a token** com as Fases
A a G, porque o `node6` carrega coordenador e rank. Ela responde "roda?" e "a
que custo?".

# Tabela comparativa: quantos segundos de espera, de verdade

Tudo o que foi medido, convertido na única unidade que decide uso em sala:
**quanto tempo o aluno espera pela resposta inteira.** Taxa em tok/s é
instrumento de diagnóstico; o que se sente é o relógio.

Premissas, explícitas porque mudam todos os números:

- **resposta de 300 tokens** — um parágrafo denso ou uma explicação curta.
- tempo total = TTFT medido + 300 ÷ geração medida.
- **um usuário por vez.** Concorrência está nas tarefas `63` e `64`.
- todas as medidas com nonce, motor aquecido e `prompt_tokens` lido do motor.

## O baseline: um modelo aceitável, não o mais rápido

O objetivo do projeto nunca foi competir com o que há de mais rápido no
mercado, então comparar com a classe "flash" (200–450 tok/s) só produz um
número grande e inútil. O baseline certo é um modelo que **as pessoas usam
para trabalho de verdade e que é lento pelos padrões do mercado**:
`Claude Opus 4.5` em modo raciocínio, que a Artificial Analysis mede em
**~46–48 tok/s com TTFT de 10,6 a 17,7 s** — as duas páginas da mesma fonte
discordam, provavelmente por serem instantâneas diferentes.

Esse TTFT de dois dígitos não é defeito de medição: **em modelo de raciocínio
o primeiro token é de raciocínio, não de resposta** — exatamente a armadilha
que nos custou um fator de 100 na Fase A. Quem usa espera mesmo esse tempo.

Para não depender de um só ponto, a tabela traz também um baseline sem
raciocínio, de 50 tok/s e TTFT de 1 s, que é a faixa de medianas publicadas
para modelos de ponta em uso interativo.

## Cenário 1 — pergunta curta, resposta de 300 tokens

É o caso do assistente de aula: o aluno digita duas linhas.

| configuração | TTFT | geração | **espera total** | a mais que o Opus 4.5 | a mais que 50 tok/s |
| :--- | ---: | ---: | ---: | ---: | ---: |
| mercado, 50 tok/s | 1,0 s | 50 tok/s | **7 s** | — | — |
| `Opus 4.5` raciocínio | 10,6 s | 46 tok/s | **17 s** | — | +10 s |
| **`Qwen3-1,7B`, 1 nó** | **1,8 s** | 7,58 tok/s | **41 s** | **+24 s** (2,4×) | +34 s (5,9×) |
| `Qwen3-4B`, 1 nó | 4,3 s | 3,44 tok/s | 1 min 32 s | +1 min 14 s (5,3×) | +1 min 25 s |
| `Qwen3-30B-A3B` TP, 4 nós | 5,1 s | 5,79 tok/s | 57 s | +40 s (3,3×) | +50 s (8,1×) |
| `Qwen3-30B-A3B` PP, 4 nós | 7,5 s | 4,01 tok/s | 1 min 22 s | +1 min 5 s (4,8×) | +1 min 15 s |
| `Qwen3-8B`, 1 nó | 8,4 s | 1,90 tok/s | 2 min 46 s | +2 min 29 s (9,7×) | +2 min 39 s |
| `gemma-4-12B`, 1 nó | 15,6 s | 1,26 tok/s | 4 min 14 s | +3 min 57 s (14,8×) | +4 min 7 s |
| `gpt-oss-120b`, 6 nós | 56,5 s | 1,94 tok/s | 3 min 31 s | +3 min 14 s (12,4×) | +3 min 24 s |

**O número que importa: 24 segundos.** É o quanto o `Qwen3-1,7B` em um nó de
2 vCPU fica atrás de um modelo comercial de raciocínio que as pessoas usam
todo dia. E o primeiro token aparece **antes** do comercial — 1,8 s contra
10,6 a 17,7 s — porque o que nos falta é velocidade de geração, não latência
de arranque.

## Cenário 2 — documento de ~2.000 tokens, resposta de 300

É o caso RAG: colar um texto e pedir resumo ou correção.

| configuração | TTFT | geração | **espera total** | a mais que o Opus 4.5 |
| :--- | ---: | ---: | ---: | ---: |
| mercado, 50 tok/s | 1,5 s | 50 tok/s | **8 s** | — |
| `Opus 4.5` raciocínio | ~11 s | 46 tok/s | **18 s** | — |
| **`Qwen3-1,7B`, 1 nó** | 1 min 14 s | 4,14 tok/s | **2 min 26 s** | **+2 min 9 s** (8,3×) |
| `Qwen3-30B-A3B` TP, 4 nós | 4 min 1 s | 4,93 tok/s | 5 min 2 s | +4 min 44 s (17,2×) |
| `Qwen3-4B`, 1 nó | 3 min 8 s | 1,90 tok/s | 5 min 46 s | +5 min 29 s (19,8×) |
| `Qwen3-30B-A3B` PP, 4 nós | 3 min 24 s | 2,03 tok/s | 5 min 52 s | +5 min 34 s (20,1×) |
| `Qwen3-8B`, 1 nó | 5 min 28 s | 1,32 tok/s | 9 min 15 s | +8 min 57 s (31,7×) |
| `gemma-4-12B`, 1 nó | 9 min 11 s | 1,08 tok/s | 13 min 49 s | +13 min 32 s (47,3×) |
| `gpt-oss-120b`, 6 nós | 11 min 28 s | 1,61 tok/s | 14 min 34 s | +14 min 16 s (48,6×) |

Aqui a conta vira. **O prefill domina**, e prefill em CPU é aritmética bruta
sobre o prompt inteiro: 2.000 tokens custam de 1 a 9 minutos *antes* da
primeira palavra. O 1,7B segura 2 min 26 s no total; o resto passa de 5 min.

## Cenário 3 — 8.000 tokens, resposta de 300

| configuração | **espera total** | a mais que o Opus 4.5 |
| :--- | ---: | ---: |
| `Opus 4.5` raciocínio | ~19 s | — |
| `Qwen3-30B-A3B` PP, 4 nós | **24 min 9 s** | +23 min 50 s |
| `Qwen3-30B-A3B` TP, 4 nós | **25 min 26 s** | +25 min 7 s |

Nenhuma escolha de engine muda a ordem de grandeza. **Prompt de 8k não é
cenário de uso desta infraestrutura**, é cenário de teste de limite.

## O que a tabela decide

1. **Viável, com escopo.** `Qwen3-1,7B` em um nó, prompt curto: 41 s contra
   17 s de um comercial de raciocínio. Para um assistente que responde
   dúvidas de aula, 24 s a mais é desconforto, não impedimento.
2. **Prompt curto é parte do projeto, não detalhe de uso.** De 50 para 2.000
   tokens de entrada, a espera do 1,7B sai de 41 s para 2 min 26 s — e dos
   outros, para 5 a 14 min. Qualquer desenho de RAG aqui tem de cortar
   contexto de forma agressiva.
3. **O MoE de 30B distribuído é o melhor dos "grandes", e perde do 1,7B em
   relógio.** 57 s contra 41 s em prompt curto. Ele existe no plano para
   provar que distribuir funciona e para rodar o que não cabe em um nó, não
   porque seja o caminho do assistente.
4. **O gargalo é geração, não arranque.** Em prompt curto nosso TTFT já é
   melhor que o de um modelo de raciocínio comercial.

### Três coisas que esta tabela NÃO diz

- **Nada sobre qualidade.** `Qwen3-1,7B` e `Opus 4.5` não são comparáveis em
  acerto, e aqui só se comparou relógio. A escolha do modelo do assistente
  precisa de uma medida de qualidade que este plano ainda não tem.
- **Nada sobre turma.** Todos os números são de um usuário por vez.
- **Os números comerciais não são nossa medição.** São de benchmarks
  públicos de terceiros, com definições de "output speed" que divergem entre
  si, e a própria fonte se contradiz no TTFT do `Opus 4.5` (10,59 contra
  17,7 s). Leia como ordem de grandeza.

# Referência: quanto mais lento que ChatGPT, Gemini ou Claude?

Pedido para dar escala aos números. **Importante sobre a procedência:** as
linhas comerciais abaixo **não são medição nossa**. São faixas de benchmarks
públicos de terceiros (Artificial Analysis e testes independentes, consultados
em 28/11/2026), com três ressalvas que impedem tratá-las como número exato:

1. Os benchmarks divergem na definição de "output speed" — algumas versões
   incluem o TTFT na taxa, outras contam só depois do primeiro token.
2. O TTFT publicado é quase sempre de **prompt curto**. Para prompt de 8.000
   tokens a linha comercial é estimativa, marcada como tal.
3. Em modelos de raciocínio, o TTFT publicado conta o primeiro token de
   **raciocínio**, não de resposta — a mesma armadilha que nos custou um fator
   de 100 na Fase A. Comparar TTFT entre serviços diferentes exige saber disso.

Então leia a tabela como **ordem de grandeza**, que é para o que serve.

| | geração (tok/s) | TTFT, prompt curto |
| :--- | ---: | ---: |
| Classe "flash/lite" comercial (GPU) | ~200–450 | ~0,35–0,5 s |
| Classe frontier comercial (GPU) | ~50–90 | ~0,6–1,0 s |
| **Nosso melhor: TP, prompt curto** | **5,79** | **5,0 s** |
| Nosso PP, prompt curto | 4,01 | 7,6 s |
| Nosso TP, 2.040 tokens | 4,93 | 239 s |
| Nosso PP, 2.040 tokens | 2,03 | 204 s |
| Nosso TP, 7.959 tokens | 2,75 | 1.420 s |
| Nosso PP, 7.959 tokens | 0,71 | 1.031 s |

## Os fatores, contra a classe frontier (~60 tok/s, ~0,8 s)

| cenário nosso | geração | TTFT |
| :--- | ---: | ---: |
| TP, prompt curto | **10× mais lento** | 6× mais lento |
| PP, prompt curto | 15× mais lento | 10× mais lento |
| TP, 2.040 tokens | 12× mais lento | **~100–200× mais lento** |
| PP, 7.959 tokens | **85× mais lento** | **~500–1.400× mais lento** |

(Os fatores de TTFT em prompt longo usam uma estimativa de 1–2 s para o lado
comercial, porque prefill em GPU corre a milhares de tokens/s. Não é número
publicado; é conta de ordem de grandeza.)

## O que esses fatores querem dizer na prática

**A geração está a um fator de 10, e isso é melhor do que parece.** 5,79 tok/s
é ~4 palavras por segundo — mais lento que ler confortavelmente, mas um texto
de 100 tokens sai em 17 s. Para uma aula que *demonstra* inferência, é
aceitável. O fator de 10 contra um datacenter com GPU, rodando num cluster de
4 máquinas de 2 vCPU sem GPU nenhuma, é na verdade o resultado positivo do
projeto — e só é possível por causa do MoE: um denso de footprint parecido
estaria a um fator de 100.

**O TTFT em prompt longo está a um fator de 100 a 1.000, e é aí que o projeto
não compete.** 2.040 tokens de contexto custam 3,5 min antes da primeira
palavra; 8.000 custam de 17 a 24 min. Nenhuma escolha de engine, paralelismo ou
quantização muda a ordem de grandeza disso, porque prefill em CPU é
aritmética bruta sem o paralelismo massivo da GPU.

**Conclusão para sala de aula**, somando com a concorrência: o cluster serve
para *mostrar como funciona* e para cargas de prompt curto com vários alunos em
fila justa (PP). Não serve para RAG interativo nem para substituir um
assistente comercial. E essa é uma conclusão medida, não uma impressão — que é
exatamente o que o plano pedia da matriz de decisão.

# Roteiro das fases seguintes (28/11/2026) — histórico

> **Este roteiro foi cumprido.** Fica como registro de como as fases F, G e H
> foram priorizadas, e porque as previsões de velocidade registradas aqui
> **antes** de baixar qualquer modelo são parte do método. O plano vigente é o
> [`PLANO.md`](PLANO.md), com as Fases I a N.


Nomes e tamanhos conferidos no HuggingFace agora, porque os do plano original
não batiam: `gemma-4-12b` está em `google/gemma-4-12B-it-qat-q4_0-gguf`,
`Devstral-Small-2-24B` em `unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF`,
`gpt-oss-120b` em `ggml-org/gpt-oss-120b-GGUF`.

| modelo | tipo | ativos | GGUF | cabe em |
| :--- | :--- | ---: | ---: | :--- |
| `Qwen3-8B` | denso | 8B | 4,68 GiB | 1 nó |
| `gemma-4-12B-it` QAT q4_0 | denso | 12B | 6,50 GiB | 1 nó |
| `Devstral-Small-2-24B` Q4_K_M | denso | 24B | 13,35 GiB | 1 nó (justo) |
| `Qwen3-30B-A3B` Q4 | **MoE** | 3B | 17,0–17,3 GiB | 2+ nós |
| `gpt-oss-120b` MXFP4 | **MoE** | 5,1B | **59,03 GiB** | **5 nós** |

## A restrição que isso revelou: o maior modelo só roda na engine que perdeu

`gpt-oss-120b` tem 59,03 GiB e **não cabe em 4 nós** (4 × 14,3 = 57,2 GiB
úteis, antes de qualquer overhead). Precisa de 5. Mas o `distributed-llama` só
roda em **2^n** nós, e 8 nós é impossível aqui: master + 8 workers + VM do
code-server = 10 instâncias, contra o teto de 9 da conta.

Então **o maior modelo do plano só pode rodar em `llama.cpp` RPC**, que aceita
qualquer número de ranks — a engine que perdeu a comparação da Fase B. É uma
inversão que nenhuma medição de velocidade mostraria, e muda a conclusão da
matriz de decisão: TP ganha em velocidade, PP ganha em **alcance**.

## Previsões por parâmetros ativos, para priorizar o que medir

A régua é a mesma: em CPU a geração é governada por parâmetros ativos. Base
medida em 4 nós, prompt curto: PP 4,01 tok/s e TP 5,79 tok/s com 3B ativos.

| modelo | ativos | previsão em PP, 4–5 nós |
| :--- | ---: | ---: |
| `gpt-oss-120b` | 5,1B | **~2,4 tok/s** |
| `gemma-4-12B` | 12B | ~1,0 tok/s |
| `Devstral-Small-2-24B` | 24B | ~0,5 tok/s |
| `Llama 3.3 70B` | 70B | **~0,17 tok/s** |

**Isso reordena a escada do plano.** `Llama 3.3 70B` aparecia como "sim" em 4
nós porque a conta de RAM fecha, mas a ~0,17 tok/s uma resposta de 100 tokens
leva 10 minutos: ele vale como **controle negativo** deliberado — a prova de
que caber na RAM não é o mesmo que ser utilizável — e não como candidato.
O `gpt-oss-120b`, ao contrário, é o único modelo grande da escada com
velocidade plausível, e só existe distribuído. É o modelo-vitrine do projeto.

## Ordem proposta, e o que de fato aconteceu

1. **Fase C** — `Qwen3-8B` em 1 nó contra 4 nós. ✅ **medida**: 4 nós compram
   de 5 a 9% e pioram o prefill. Distribuir só vale quando o modelo não cabe.
2. **Concorrência** — 1, 2 e 4 simultâneas nas duas engines. ✅ **medida**
   (Fase D), com duas correções de método: "sem `-np`" já são 4 slots, e vazão
   é tokens ÷ relógio, não soma de `tps`. A hipótese de que "PP vira o jogo em
   concorrência" **caiu**: +14%, não 2 a 3×.
3. **Denso contra MoE no mesmo nó** — `gemma-4-12B`. ✅ **medida** (Fase E):
   distribuir é **pior em todas as medidas**, −26 a −29%. E a régua de
   parâmetros ativos acertou na casa decimal (1,25 previsto, 1,26 medido).
4. **`gpt-oss-120b`** — ✅ **medido** (Fase H), mas em **6 ranks, não 5**: o
   `llama.cpp` dá 11.777 Mi ao `rank1` contra ~10.120 aos do meio, e com cinco
   o rank mais carregado estoura. 1,94 tok/s, dentro da previsão de 1,8 a 2,0.
5. **Fluxos n8n + Model Routing com dois motores** — ⏳ é a
   [Fase K](PLANO.md).
6. **FinOps e trilha de GPU** — ⏳ é a [Fase M](PLANO.md); a parte de GPU está
   bloqueada por falta de instância livre (8 de 9 ocupadas).
7. **Caos / resiliência** — ⏳ é a [Fase N](PLANO.md).

Duas fases entraram **fora deste roteiro**, e as duas vieram de resultado
anterior, não de planejamento:

- a **Fase F** (4B e 1,7B em um nó), porque a Fase C decidiu *onde* a rota
  simples roda e deixou o *tamanho* em aberto;
- a **Fase G** (réplicas, uma por nó), porque a Fase D mostrou que nenhuma
  configuração de 30B distribuído passa de 3,75 tok/s agregados — e "comparar
  com vários nós" tinha um segundo sentido que o plano nunca havia medido.

# Restrições Obrigatórias (Ambiente AWS Academy)
- **Compatibilidade estrita com AWS Academy (Learner Lab / Vocareum):**
  - **Instâncias EC2 (validado por dry-run em 2026-11-27 — ver `AWSACADEMY-RESTRICOES.md`):**
    - O teto é **`.large`**, não `xlarge`. Todo `xlarge` ou maior recebe *explicit deny* da policy `Pvoclabs2`. O documento é explícito: "If you attempt to launch a larger instance type, **it will be terminated**" — ou seja, a falha é **silenciosa e tardia**, não um erro no launch.
    - **Todo tipo permitido tem 2 vCPU.** Não existe instância com mais núcleos neste lab: a capacidade de CPU só cresce por número de nós.
    - Dois limites simultâneos: **9 instâncias** na região e **32 vCPU** concorrentes. Com `.large` = 2 vCPU, **o limite de 9 instâncias aperta primeiro**.
    - Escolha por gargalo, não por hábito: **`r5.large` (16 GiB)** para capacidade de modelo, **`c5n.large` (até 25 Gbps)** para o teste de rede do tensor parallelism, **`m6i.large`** para equilíbrio. `t2.large` é o pior do conjunto permitido — burstável (créditos esgotam em ~40 min de carga plena e cai para 60% de baseline) e rede "Low to Moderate".
  - **IAM e orquestrador (decidido, não reabrir):** **kubeadm sobre EC2**. Não é preferência: o EKS foi tentado neste mesmo ambiente e rendeu 40 commits de atrito não mergeados na branch `eks` do repo `config` — IAM, driver CSI de EBS, node groups presos em `CREATING`, e um verificador de orçamento de instâncias que precisou ser escrito. O lab já roda kubeadm v1.37.3 com containerd, provisionado por `config@genai`. Sobre IAM: anexar o `LabInstanceProfile` pré-existente aos nós é permitido e recomendado (dá S3 para o cache dos GGUF e credenciais que se renovam sozinhas); **criar** role ou policy não é.
  - **Sessões (a premissa de "efêmero" está errada):** o documento diz que "any data and resources that you created in the AWS account **will be retained**" e que "Running EC2 instances will be **stopped and then automatically restarted** the next time you start a session". As instâncias são **paradas e reiniciadas**, não terminadas: **o EBS sobrevive entre sessões, e com ele os GGUF já baixados**. Portanto:
    - quem destrói os modelos é o `terraform destroy` (`destruir.sh`), não o fim da sessão — evite destruir entre fases de teste;
    - EBS de instância **parada continua consumindo orçamento**: dimensione o disco por isso, não por folga (volume máximo de 100 GB, `gp2`/`gp3`/`sc1`/`standard`);
    - as credenciais do lab **são temporárias e expiram no meio do trabalho** (`ExpiredToken` observado). Anexar o `LabInstanceProfile` aos nós resolve de raiz, porque passam a renovar sozinhos pelo metadata — e é explicitamente permitido, já que a role existe e não está sendo criada.
    - ainda vale priorizar automação (Terraform/Ansible/user-data), mas para **reconstruir** o cluster, não para recuperar downloads.
- **Estilo de Resposta:** Seja direto, técnico e pragmático; aponte claramente os gargalos reais de rede e RAM onde a abordagem em CPU pode falhar.
- **Execução Modular:** Comece entregando a **Etapa 1 (Curadoria de Ferramentas, Dimensionamento no AWS Academy e Arquitetura/Estrutura do Repositório)** e pergunte se pode avançar para a Etapa 2 (Manifestos K8s, LangGraph e workflows n8n).
