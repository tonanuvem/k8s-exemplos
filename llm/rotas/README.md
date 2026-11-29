# As duas rotas em produção: síncrona e assíncrona

Os manifestos que sobem as **duas rotas ao mesmo tempo** — o que nenhuma fase
de A a H fez, porque todas tinham um motor por vez no ar.

| | **síncrona** (balcão) | **assíncrona** (caixinha) |
| :--- | :--- | :--- |
| cenário | chatbot: pergunta curta | triagem de comentário de rede social ou e-mail |
| motor | réplicas de `Qwen3-1.7B`, uma por nó | `Qwen3-30B-A3B` em tensor paralelo, 4 nós |
| entrada | `POST /webhook/chat` → responde na requisição | `POST /webhook/triagem` → `202` com id e posição |
| relógio | 16 s, primeira palavra em 2,4 s | 1 min 43 s por item, 35,1 itens/hora |
| o que decide | **TTFT** e p95 | **itens/hora** e se a fila drena |

As previsões e os critérios estão em [`../PLANO.md`](../PLANO.md); o desenho da
camada em [`../n8n/README.md`](../n8n/README.md).

## O arranjo de nós, que decide o `replicas` do balcão

| nó | o que roda |
| :--- | :--- |
| `node1`, `node2`, `node3` | `dworker-esperto-1..3` — os ranks do tensor paralelo |
| `node5` | `motor-esperto` (o root, que faz mmap do `.m`) + n8n + os LangGraph |
| `node4`, `node6` | as **2 réplicas** do balcão |

São **seis** nós de trabalho. O master tem o taint de control-plane e não
recebe pod nenhum deste projeto — então o número que vale é 6, não 7. A rota
assíncrona come quatro, e sobram dois.

É essa a conta da "pegadinha de máquinas" que o plano registra: **escolher
pipeline paralelo para a rota assíncrona** (4 ranks + 1 coordenador = cinco
nós) **deixaria uma réplica só no balcão** — e o balcão é onde tem gente
esperando.

Para medir a rota síncrona sozinha (Fase L, parte a), derrube o esperto e
espalhe o balcão pelos seis:

```bash
kubectl -n llm scale deploy/motor-esperto --replicas=0
for i in 1 2 3; do kubectl -n llm scale deploy/dworker-esperto-$i --replicas=0; done
kubectl -n llm scale deploy/motor-rapido --replicas=6
```

## A armadilha que os labels novos evitam

O Service `motor` da fase2 seleciona `app=motor`. Com os dois motores no ar
usando esse label, ele passaria a **balancear entre o `Qwen3-1.7B` e o
`Qwen3-30B-A3B`**: a mesma requisição cairia num ou no outro, sem erro, sem
aviso, e a medição viraria lixo silenciosamente.

Por isso os pods daqui usam `app: motor-rota` com `rota: rapida|esperta`, e
cada rota tem o seu Service:

| Service | seleciona | quem usa |
| :--- | :--- | :--- |
| `motor-rapido` | `app=motor-rota, rota=rapida` | `langgraph-rapido` |
| `motor-esperto` | `app=motor-rota, rota=esperta` | `langgraph-esperto` |
| `motor` (fase2) | `app=motor` | as fases A a H e a rodada do teto, que rodam sozinhas |

E o `podAntiAffinity` de todos os pods repele `motor-rota`, `motor` **e**
`dworker` no mesmo nó: uma réplica do balcão dividindo 2 vCPU com um rank de
tensor paralelo contaminaria as duas medições, e em TP o token espera o nó mais
lento **a cada camada**. Réplica que não acha nó livre fica `Pending` — que é
o comportamento honesto, e visível em `kubectl get pods`.

## Dependências

| precisa existir | de onde vem |
| :--- | :--- |
| ConfigMap `langgraph-app` | [`../fase2/20-langgraph.yaml`](../fase2/20-langgraph.yaml) — este diretório **não** duplica o código do app, para não haver duas cópias divergindo |
| `/models/dllama-model/*.m` no `node5` | o Job de [`../faseB/45-modelo.yaml`](../faseB/45-modelo.yaml) |
| `/models/gguf/Qwen3-1.7B-Q4_K_M.gguf` em cada nó do balcão | baixado pelo `initContainer`, idempotente |

## Subir

```bash
sh aplicar.sh --conferir   # kubectl apply --dry-run=server; nao altera nada
sh aplicar.sh              # sobe de verdade
```

## Os quatro fluxos do n8n

Em [`fluxos/`](fluxos/), importáveis com:

```bash
kubectl -n llm cp fluxos llm/$(kubectl -n llm get pod -l app=n8n -o name | cut -d/ -f2):/models/n8n/fluxos
kubectl -n llm exec deploy/n8n -c n8n -- n8n import:workflow --separate --input=/models/n8n/fluxos
```

| fluxo | papel |
| :--- | :--- |
| `chat-sincrono` | webhook que responde na mesma requisição, **timeout de 60 s** |
| `triagem-assincrona` | grava a tarefa e responde `202` com id e **posição na fila** |
| `triagem-consumidor` | consome uma tarefa por minuto, **timeout de 600 s** |
| `bateria-fase-i` | dispara a bateria já montada, uma por vez |

**O timeout é por rota, e não é detalhe.** Numa rota em que alguém espera,
600 s é esperar por nada — 60 s já é três vezes o pior caso medido. Na
assíncrona o pior caso é 5 min 39 s (`gpt-oss-120b` numa página), então 600 s
dá margem real e, mais importante, **faz a falha falhar rápido**: com
`EXECUTIONS_TIMEOUT=3600` e um rank morto, o nó ficaria pendurado uma hora por
item.

**O consumidor não apaga a tarefa depois de processar.** "Pendente" é *tem
`.json` e não tem `.feito`*. Isso dá de graça a propriedade que a Fase N vai
medir: se o motor morrer no meio, a tarefa continua pendente e volta a ser
pega — enquanto na rota síncrona a requisição morre na cara de quem esperava.

## A bateria da Fase I: o script mede, o fluxo acompanha

```bash
sh ../faseI/bateria.sh --montar    # escreve bateria.json, a entrada do fluxo
sh ../faseI/bateria.sh             # roda a bateria inteira e grava os resultados
EMBARALHAR=1 sh ../faseI/bateria.sh  # a rodada de controle da Fase J
python3 ../faseI/avaliar.py --resultados ~/resultados-fase-I
```

Os dois caminhos gravam **o mesmo esquema de arquivo**, então o `avaliar.py`
não distingue qual produziu o resultado. O script existe por duas razões:
montar prompt a partir dos anexos é trabalho de script, não de nó de fluxo; e
a medição não pode depender de um import de UI dar certo.

E uma diferença de método em relação ao [`medir.sh`](../medir.sh), de
propósito: **a bateria não usa nonce.** O `medir.sh` põe nonce para impedir
reuso de prefixo, porque medir prefill com cache mede o cache. Aqui três
perguntas compartilham o mesmo anexo e o reuso **é objeto de medição** — a
ordem padrão é agrupada por anexo, e `EMBARALHAR=1` é o controle. As duas
rodadas comparadas são o experimento da Fase J.

## O que foi verificado, e o que não foi

Verificado no cluster recriado em 29/11/2026, logo depois da subida do zero:

- **os manifestos passam no `--dry-run=server`.** Os 14 objetos das três
  listas — `motor-rapido`, os três `dworker-esperto`, `motor-esperto`, os dois
  LangGraph e os cinco Services — foram aceitos pelo apiserver de verdade.
- **os quatro fluxos importam.** `n8n import:workflow --separate` respondeu
  `Successfully imported 4 workflows`, e os quatro aparecem em
  `n8n list:workflow` com id.
- **os dez tipos de nó existem** no n8n 2.50.3 instalado: `webhook`, `code`,
  `httpRequest`, `convertToFile`, `readWriteFile`, `respondToWebhook`,
  `scheduleTrigger`, `splitInBatches`, `manualTrigger` e `extractFromFile`.
  Conferido contra o `dist/known/nodes.json` do `n8n-nodes-base`, que é a lista
  autoritativa — "tipo de nó não reconhecido" era o risco real de JSON escrito
  à mão, e ele não se concretizou.

O que **continua sem prova**:

- **`typeVersion` e nome de parâmetro de cada nó.** Importar e ter o tipo
  reconhecido não garante que a versão do nó aceita exatamente os campos que eu
  escrevi; isso só aparece em execução. E `n8n execute` **não roda dentro deste
  container** — a porta 5679 do Task Broker já está em uso pelo n8n servidor,
  e o CLI falha com "Do you have another instance of n8n running already?".
  A validação de execução acontece na primeira bateria de verdade.
- **Os arquivos em [`fluxos/`](fluxos/) já são o export do que rodou.** Foram
  escritos à mão, importados, executados no cluster e depois exportados de
  volta por `n8n export:workflow`. O n8n **não alterou nenhum `typeVersion`**
  dos que eu havia escolhido, nos três fluxos — o que era o risco principal de
  JSON escrito à mão.

## O consumidor fica como fluxo, e por quê

Decidido em 29/11/2026, com os dois caminhos funcionando — não por preferência.

Ele tem **dez nós** para fazer o que um script faz em quinze linhas, e **três
deles existem só para contornar o n8n**:

| nó | contorna o quê |
| :--- | :--- |
| `Extrair tarefas` | o nó de leitura entrega o conteúdo em binário no disco, por id — fora do alcance do Python |
| `Juntar` (Merge) | não há `_('Nó')` em Python, e o `Montar resultado` precisa da tarefa **e** da resposta |
| sobregravar na fila | não existe nó para apagar arquivo; o resultado é gravado **por cima** do arquivo da fila, que passa a ter `fase` e a dizer de si mesmo que foi feito |

O que o fluxo compra em troca: o canvas mostra a fila andando sem ninguém
abrir SSH, e quem for mexer não precisa saber ler shell. Para um laboratório
de aula isso vale os três nós extras — e a alternativa, um script, continua
existindo ao lado no [`bateria.sh`](../faseI/bateria.sh), que é quem mede.

## O primeiro sinal da Fase I, sem querer

Duas perguntas da bateria passaram pelo chat durante os testes, e o
`Qwen3-1.7B` **acertou uma e errou a outra**:

| pergunta | resposta | |
| :--- | :--- | :--- |
| `sin-01` — "Quanto é 15% de 80?" | "15% de 80 é 12." | certo |
| `sin-02` — "Quantos minutos tem uma hora e meia?" | "30 minutos." | **errado** (são 90) |

E o erro é **determinístico**: o LangGraph fixa `temperature=0` (conferido na
linha 43 do [`fase2/20-langgraph.yaml`](../fase2/20-langgraph.yaml)), então não
é azar de amostragem — é reprodutível.

Isso não é a Fase I, é anedota de duas perguntas em um motor. Mas é
exatamente o tipo de erro que a previsão registrada esperava do modelo pequeno,
e ele apareceu na primeira vez que alguém perguntou.
- **o `prompt_tokens` não vem do LangGraph.** O `/run` devolve `ttft_s`, `tps`,
  `tokens` e `tokens_raciocinio`, mas não o número de tokens do prompt. Então o
  `bateria.sh` grava `null` e o `avaliar.py` deixa o V2 (prefill em ms/token)
  **vazio** — nunca estimado. Quem quiser o V2 precisa acrescentar
  `usage.prompt_tokens` ao app do LangGraph, que é mudança no caminho medido e
  por isso não foi feita aqui.
