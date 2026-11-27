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

# Entregáveis Esperados

## 1. Curadoria de Ferramentas, Arquitetura e Estrutura do Repositório
- Valide os projetos de exemplo e sugira alternativas mais modernas/adequadas, justificando a escolha final.
- Proponha uma estrutura de repositório limpa e reproduzível (Python com `uv`, Docker, Kubernetes/K3s ou EKS): `/infra`, `/k8s`, `/benchmarks`, `/client_app`, `/n8n_workflows`, `/docs`.
- Defina a estratégia de rede (mesma AZ, Headless Services) e de armazenamento compartilhado (ex: EFS ou NFS simples entre nós) compatível com as restrições do ambiente.

## 2. Implementação Base (Infraestrutura + Cliente + n8n)
Forneça os arquivos essenciais prontos para uso:
- Manifestos Kubernetes (`StatefulSet` / `Deployment` e `Service`) para subir um cluster de 1 nó coordenador + 3 nós workers para as 2 ferramentas mais promissoras (ex: `llama.cpp` RPC e `distributed-llama` ou substituta recomendada).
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
- **Visão Executiva / FinOps:** Custo estimado por 1 milhão de tokens e tabela comparativa de viabilidade (custo de múltiplos nós CPU vs. viabilidade prática de latência).

## 5. Matriz de Decisão Final
Gere um template de tabela comparativa com pesos (Facilidade de Deploy no K8s, Velocidade em CPU, Tolerância a Falhas, Maturidade da API OpenAI-Compatible, Integração com n8n/LangGraph) para embasar a decisão técnica e executiva.

# Restrições Obrigatórias (Ambiente AWS Academy)
- **Compatibilidade estrita com AWS Academy (Learner Lab / Vocareum):**
  - **Instâncias EC2:** Dimensione a arquitetura e a escolha dos modelos estritamente para as instâncias CPU disponíveis no AWS Academy (tipicamente famílias **`t3`**, **`t2`**, **`m5`**, **`c5`** até `large`/`xlarge`, sem acesso a instâncias GPU como `g5`/`p3`). Especifique qual tipo de instância EC2 do AWS Academy usar para os nós (ex: 4x `t3.large` ou `c5.xlarge` / `m5.xlarge`, respeitando o teto de vCPUs e orçamento do lab).
  - **IAM e Serviços:** Respeite as limitações de IAM do AWS Academy (uso da `LabRole` pré-existente, sem permissão para criar roles/policies customizadas; considere **K3s** ou **kubeadm** sobre EC2 caso o EKS traga atrito ou consumo excessivo de orçamento no lab).
  - **Sessões Efêmeras:** Como o lab pausa/encerra após algumas horas, priorize scripts automatizados (Terraform, Ansible ou bash/user-data) e armazenamento persistente simples (EBS/EFS) para não perder o download dos modelos GGUF entre sessões.
- **Estilo de Resposta:** Seja direto, técnico e pragmático; aponte claramente os gargalos reais de rede e RAM onde a abordagem em CPU pode falhar.
- **Execução Modular:** Comece entregando a **Etapa 1 (Curadoria de Ferramentas, Dimensionamento no AWS Academy e Arquitetura/Estrutura do Repositório)** e pergunte se pode avançar para a Etapa 2 (Manifestos K8s, LangGraph e workflows n8n).
