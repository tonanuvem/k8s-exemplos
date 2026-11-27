# Papel
Atue como um Arquiteto Sênior de MLOps, Infraestrutura de IA e SRE especializado em inferência distribuída de LLMs em clusters baseados exclusivamente em CPU (Kubernetes / AWS EC2).

# Contexto e Objetivo
Preciso construir um projeto completo de engenharia e benchmarking para avaliar na prática projetos open-source focados em **inferência distribuída de LLMs em CPU** — ou seja, soluções capazes de unir a RAM e a CPU de múltiplos nós via rede (Pipeline Parallelism, Tensor Parallelism ou Ring Partitioning) para rodar modelos maiores (ex: 7B, 14B ou 32B quantizados) que não caberiam na memória de uma única máquina pequena.

Como ponto de partida, considere os seguintes projetos como **exemplos iniciais**:
- **`llama.cpp` (modo `rpc-server` + `llama-server`)** — Pipeline / Layer Splitting.
- **`distributed-llama`** — Tensor Parallelism em C++.
- **`Exo`** — Ring Memory Partitioning (P2P).
- **`Petals`** — Pipeline Parallelism tolerante a falhas (Swarm).

> **Importante:** Antes de fechar o escopo, avalie se existem **outros projetos open-source mais modernos, eficientes ou adequados** para inferência distribuída em CPU (ex: evoluções recentes de `vLLM` CPU, `KTransformers`, `Prima.cpp`, `Ray`, etc.) e proponha a lista final de 3 a 4 ferramentas que realmente valem a pena comparar no cenário restrito descrito abaixo.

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

## Alocação em fases — nunca 8 rodando ao mesmo tempo

Os cenários do item 3 não precisam coexistir. Separe em fases e o pico cai:

**Fase A — anel distribuído (4 ranks):** 1 master + 4x `r5.large` (ranks) +
1 nó de aplicação (n8n, LangGraph, Prometheus) = **6 de cluster + 1 code-server = 7**.

**Fase B — baseline e controle GPU:** 1 master + 1x `r5.large` (baseline de 1 nó,
mesmo tipo dos ranks, senão não é comparável) + 1x `g6f.large` (controle GPU) +
1 nó de aplicação = **4 de cluster + 1 code-server = 5**.

O nó de aplicação fica **fora** dos ranks de propósito: coletar métricas carrega
o apiserver e o Prometheus justamente durante a medição, e num rank isso
contaminaria o resultado.

> **A verificar:** instância **parada** conta para o limite de 9? O texto diz
> "no more than nine (9) instances (of any size) in a Region **at once**",
> enquanto o limite de vCPU fala em "**concurrently running**". Se parada não
> contar, dá para manter as 8 criadas e só ligar as da fase. Testar antes de
> depender disso — a punição por estourar é silenciosa e tardia.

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

Com os ~11 GB/s agregados medidos por nó:

| Modelo | Lido por token | Estimativa |
| :--- | :--- | :--- |
| `Devstral-24B` (denso) | ~14,3 GB | **~0,8 tok/s** |
| `gemma-4-26B-A4B` (MoE) | ~2,2 GB | **~5 tok/s** |
| `Qwen3.6-35B-A3B` (MoE) | ~1,7 GB | **~6,5 tok/s** |
| `gpt-oss-120b` (MoE, 5 nós) | ~2,8 GB | **~4 tok/s** |

**MoE transforma ~0,8 tok/s em ~5–6 tok/s no mesmo hardware.** Os densos entram
como controle — para mostrar o custo de não ser MoE — não como candidatos.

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
- **Restrição de AZ — esta é real.** `g6f.large` **não é ofertado em
  `us-east-1f`**, que é onde a subnet do cluster está. Só em `1a`, `1b`, `1c` e
  `1d`. Como é um baseline de um nó só, sem tráfego distribuído, rodar em outra
  AZ não prejudica a medição — mas exige **subnet própria**, fora do terraform do
  cluster. A VM do code-server já está em `us-east-1a`, que oferta o tipo.
- **Recomendação: rodar este nó fora do Kubernetes**, via SSH. Evita device
  plugin, evita cluster cross-AZ, e a DLAMI já traz tudo instalado.
- **Onde entra nos entregáveis:** uma coluna de referência na Matriz de Decisão
  (item 5) e uma linha obrigatória no comparativo de FinOps (item 4).

# Entregáveis Esperados

## 1. Curadoria de Ferramentas, Arquitetura e Estrutura do Repositório
- Valide os projetos de exemplo e sugira alternativas mais modernas/adequadas, justificando a escolha final.
- Proponha uma estrutura de repositório limpa e reproduzível (Python com `uv`, Docker, Kubernetes/K3s ou EKS): `/infra`, `/k8s`, `/benchmarks`, `/client_app`, `/n8n_workflows`, `/docs`.
- Defina a estratégia de rede (mesma AZ, Headless Services) e de armazenamento compartilhado (ex: EFS ou NFS simples entre nós) compatível com as restrições do ambiente.

## 2. Implementação Base (Infraestrutura + Cliente + n8n)
Forneça os arquivos essenciais prontos para uso:
- Manifestos Kubernetes (`StatefulSet` / `Deployment` e `Service`) para subir um cluster de 1 nó coordenador + 3 nós workers (ou seja, **4 ranks = 2²**, exigência do `distributed-llama`) para as 2 ferramentas mais promissoras. Um pod de inferência **por nó**, com `podAntiAffinity` e `requests` de memória reais: dois ranks no mesmo nó de 2 vCPU dividem a banda de memória e invalidam a medição.
- Módulo em Python usando **LangChain / LangGraph** consumindo o endpoint OpenAI-compatible com um fluxo padronizado (extração estruturada em JSON + resumo analítico), exposto também via API/Webhook para ser acionado pelo n8n.
- Arquitetura e JSON base (ou passo a passo detalhado dos nós) de **workflows no n8n** cobrindo: (a) disparo em lote do benchmark + consolidação em relatório executivo, (b) roteamento inteligente por complexidade (*Model Routing*) e (c) tratamento de falhas com *Error Trigger* + *fallback* e etapa de *Human-in-the-Loop*.

## 3. Plano de Testes e Cenários de Stress
Crie um roteiro reproduzível cobrindo:
- **Baseline vs. Distribuído:** Modelo menor em 1 nó vs. modelo maior distribuído em 2 e 4 nós.
- **Escalabilidade de Contexto:** Prompts de 512, 2.048 e 4.096 tokens (impacto no *Time to First Token*).
- **Teste de Caos / Resiliência:** Derrubar 1 pod worker durante a geração de tokens e medir o comportamento no LangGraph e o acionamento do *Error Trigger* / *fallback* no n8n.
- **Concorrência:** 1, 2 e 4 requisições simultâneas.

## 4. Indicadores de Qualidade e Métricas (KPIs)
Defina uma suíte de coleta de métricas (com script Python para consolidar em CSV/Markdown) avaliando:
- **Performance:** `TTFT` (Time to First Token), `TPS` (Tokens/s) e `Latência E2E`.
- **Infraestrutura:** Consumo de RAM por nó (equilíbrio do particionamento), uso de CPU (%) e tráfego de rede entre nós.
- **Qualidade:** Taxa de sucesso em *Structured Output* (JSON válido), taxa de erros HTTP/Timeouts e determinismo (`temperature=0`).
- **Visão Executiva / FinOps:** Custo estimado por 1 milhão de tokens e tabela comparativa de viabilidade (custo de múltiplos nós CPU vs. viabilidade prática de latência). **Linha obrigatória:** o mesmo custo/1M tokens para `1x g6f.large` (GPU fracionada), que é a referência contra a qual o cluster de CPU tem de se justificar. Os preços on-demand precisam vir da calculadora da AWS: a `pricing:GetProducts` é negada pela policy do lab.

## 5. Matriz de Decisão Final
Gere um template de tabela comparativa com pesos (Facilidade de Deploy no K8s, Velocidade em CPU, Tolerância a Falhas, Maturidade da API OpenAI-Compatible, Integração com n8n/LangGraph) para embasar a decisão técnica e executiva.

# Restrições Obrigatórias (Ambiente AWS Academy)
- **Compatibilidade estrita com AWS Academy (Learner Lab / Vocareum):**
  - **Instâncias EC2 (validado por dry-run em 2026-11-27 — ver `AWSACADEMY-RESTRICOES.md`):**
    - O teto é **`.large`**, não `xlarge`. Todo `xlarge` ou maior recebe *explicit deny* da policy `Pvoclabs2`. O documento é explícito: "If you attempt to launch a larger instance type, **it will be terminated**" — ou seja, a falha é **silenciosa e tardia**, não um erro no launch.
    - **Todo tipo permitido tem 2 vCPU.** Não existe instância com mais núcleos neste lab: a capacidade de CPU só cresce por número de nós.
    - Dois limites simultâneos: **9 instâncias** na região e **32 vCPU** concorrentes. Com `.large` = 2 vCPU, **o limite de 9 instâncias aperta primeiro**.
    - Escolha por gargalo, não por hábito: **`r5.large` (16 GiB)** para capacidade de modelo, **`c5n.large` (até 25 Gbps)** para o teste de rede do tensor parallelism, **`m6i.large`** para equilíbrio. `t2.large` é o pior do conjunto permitido — burstável (créditos esgotam em ~40 min de carga plena e cai para 60% de baseline) e rede "Low to Moderate".
  - **IAM e Serviços:** Respeite as limitações de IAM do AWS Academy (uso da `LabRole` pré-existente, sem permissão para criar roles/policies customizadas; considere **K3s** ou **kubeadm** sobre EC2 caso o EKS traga atrito ou consumo excessivo de orçamento no lab).
  - **Sessões (a premissa de "efêmero" está errada):** o documento diz que "any data and resources that you created in the AWS account **will be retained**" e que "Running EC2 instances will be **stopped and then automatically restarted** the next time you start a session". As instâncias são **paradas e reiniciadas**, não terminadas: **o EBS sobrevive entre sessões, e com ele os GGUF já baixados**. Portanto:
    - quem destrói os modelos é o `terraform destroy` (`destruir.sh`), não o fim da sessão — evite destruir entre fases de teste;
    - EBS de instância **parada continua consumindo orçamento**: dimensione o disco por isso, não por folga (volume máximo de 100 GB, `gp2`/`gp3`/`sc1`/`standard`);
    - as credenciais do lab **são temporárias e expiram no meio do trabalho** (`ExpiredToken` observado). Anexar o `LabInstanceProfile` aos nós resolve de raiz, porque passam a renovar sozinhos pelo metadata — e é explicitamente permitido, já que a role existe e não está sendo criada.
    - ainda vale priorizar automação (Terraform/Ansible/user-data), mas para **reconstruir** o cluster, não para recuperar downloads.
- **Estilo de Resposta:** Seja direto, técnico e pragmático; aponte claramente os gargalos reais de rede e RAM onde a abordagem em CPU pode falhar.
- **Execução Modular:** Comece entregando a **Etapa 1 (Curadoria de Ferramentas, Dimensionamento no AWS Academy e Arquitetura/Estrutura do Repositório)** e pergunte se pode avançar para a Etapa 2 (Manifestos K8s, LangGraph e workflows n8n).
