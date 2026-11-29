# O painel das Fases I a N: o n8n conduzindo as baterias

Até a Fase H a medição era `sh medir.sh` no master e o resultado era log de
texto. Serviu para infraestrutura. **Não serve para qualidade**, por uma razão
simples: qualidade exige guardar a *resposta inteira* de cada modelo a cada
pergunta, para conferir depois — e log de texto perde isso.

Daqui em diante o n8n é quem conduz. O papel dele, em três verbos:

- **dispara** uma pergunta por vez, na ordem definida pelo arquivo de perguntas;
- **grava** a resposta completa e as métricas, um arquivo por resposta;
- **mostra** o progresso no canvas, sem ninguém abrir SSH.

## O que o n8n NÃO faz, e por quê

**Não gera carga simultânea.** O n8n executa em fila com um worker; 30
requisições "ao mesmo tempo" disparadas por ele sairiam serializadas e a
medição da Fase L seria falsa. Quem gera carga continua sendo
[`concorrencia.sh`](../concorrencia.sh) — o n8n coleta o resultado e mostra.

**Não mede TTFT por conta própria.** O nó HTTP Request só vê o corpo completo
da resposta, nunca o primeiro token. Por isso ele não fala com o motor: fala
com o LangGraph, que é o único caminho instrumentado token a token deste
projeto, e que já devolve `ttft_s`, `ttfa_s`, `tps`, `tokens` e
`tokens_raciocinio`.

## O caminho, e por que são dois LangGraph

```
n8n  ──> langgraph-rapido  (MOTOR_BASE_URL=http://motor-rapido:8080/v1)  ──> 4 réplicas Qwen3-1.7B
     └─> langgraph-esperto (MOTOR_BASE_URL=http://motor-esperto:8080/v1) ──> Qwen3-30B-A3B TP
```

O `/run` do LangGraph tem **destino fixo** em `MOTOR_BASE_URL`, lido do
ambiente no start. Para duas portas há duas saídas possíveis:

| alternativa | por que foi recusada / aceita |
| :--- | :--- |
| nó HTTP do n8n falando direto com cada motor | **recusada**: perde o TTFT, que é metade dos indicadores de velocidade |
| mudar o LangGraph para aceitar destino no corpo do pedido | **recusada por ora**: mexe no único caminho que produziu as 103 medições anteriores, e quebraria a comparabilidade com elas |
| **duas instâncias do LangGraph, uma por motor** | **aceita**: mesmo código, mesma instrumentação, zero mudança no caminho medido. Custa dois pods de 3 m de CPU e 132 MiB no node5, medidos na Fase H |

## Onde os resultados ficam

**`/models/n8n/resultados/<fase>/<pergunta_id>-<motor>.json`** — um arquivo por
resposta.

O caminho tem de ser **dentro de `/models/n8n`**, e isso não é detalhe de
gosto: o `initContainer` do [`fase2/30-n8n.yaml`](../fase2/30-n8n.yaml) faz
`chown 1000:1000` só em `/models/n8n`, e o resto de `/models` é de `root`. O
n8n roda como uid 1000 e **falharia ao gravar em `/models/resultados`**.

**Um arquivo por resposta, não um `jsonl` em append**, por duas razões:

- o nó Read/Write Files from Disk **sobrescreve**, não anexa — append daria um
  `Code` node fazendo malabarismo com o arquivo inteiro em memória;
- com um arquivo por resposta a bateria fica **retomável**: o fluxo pula a
  pergunta cujo arquivo já existe, que é a mesma propriedade que a
  [fila](../fila/README.md) tem, e pela mesma razão — o lab expira sozinho e já
  custou uma bateria pela metade.

O `jsonl` consolidado é **derivado**, escrito por
[`../faseI/avaliar.py`](../faseI/avaliar.py), que também calcula os
indicadores.

### O esquema de cada arquivo

```json
{
  "fase": "I",
  "pergunta_id": "cod-03",
  "familia": "codigo",
  "anexo": "anexos/deployment-parcial.md",
  "motor": "rapido",
  "modelo": "Qwen3-1.7B",
  "topologia": "4 replicas, 1 no cada",

  "resposta": "<texto completo, sem corte>",
  "raciocinio": "",

  "prompt_tokens": 651,
  "ttft_s": 26.4,
  "tps": 4.11,
  "tokens": 148,
  "tokens_raciocinio": 0,

  "relogio_s": 62.9,
  "iniciado_em": "2026-11-30T14:02:11-03:00",
  "erro": null
}
```

Os quatro campos do meio vêm do LangGraph. O `relogio_s` é do **próprio n8n**,
de ponta a ponta: `relogio_s − (ttft_s + tokens/tps)` é o indicador **V5**, o
custo da camada, que o plano previa em menos de 100 ms e que agora fica medido
em vez de presumido.

`tokens_raciocinio` é **guarda, não indicador**: tem de ser zero. Se não for, o
`/no_think` falhou e aquela linha mediu raciocínio invisível, não prefill — foi
o erro que fez a Fase 2 medir 36 s onde o prefill real era 1,06 s.

## O fluxo, nó por nó

| nó | tipo | o que faz |
| :--- | :--- | :--- |
| `Disparar` | Manual / Schedule Trigger | manual durante o desenvolvimento, agendado para a bateria longa |
| `Ler perguntas` | Read/Write Files from Disk | lê `perguntas.json` do `/models/n8n/bateria/` |
| `Expandir` | Code | monta o produto perguntas × motores, **ordenado por anexo** (ver Fase J: agrupar é relógio de graça) |
| `Já respondida?` | Code + If | pula se o arquivo de saída já existe — é o que torna a bateria retomável |
| `Uma por vez` | Loop Over Items, **batch = 1** | serial de propósito: medir uma coisa por vez é a regra do projeto |
| `Chamar motor` | HTTP Request | `POST http://langgraph-{{ $json.motor }}:8000/run`, corpo `{"prompt": ...}`, **timeout 600000 ms** |
| `Gravar` | Read/Write Files from Disk | escreve o JSON do esquema acima |
| `Resumo` | Code | conta respondidas, falhas e relógio acumulado, para o canvas mostrar |

**O timeout de 600 s é escolhido, não default.** O pior caso medido de uma
pergunta de uma página é 5 min 38 s (`gpt-oss-120b`), e o default do n8n
derrubaria execução legítima. Mas o oposto também é armadilha: com
`EXECUTIONS_TIMEOUT=3600` e um rank morto, o nó ficaria **pendurado uma hora**
por pergunta. 600 s dá margem ao pior caso real e **faz a falha falhar rápido
e ficar registrada** — que é exatamente o que a Fase N precisa medir.

## Versionar e importar

O JSON do fluxo é **exportado da instância que rodou**, não escrito à mão:

```bash
kubectl -n llm exec deploy/n8n -c n8n -- \
  n8n export:workflow --all --separate --output=/models/n8n/fluxos
kubectl -n llm cp llm/n8n:/models/n8n/fluxos ./faseK/fluxos
```

e volta com

```bash
kubectl -n llm exec deploy/n8n -c n8n -- \
  n8n import:workflow --separate --input=/models/n8n/fluxos
```

Fluxo escrito à mão em JSON não é verificável — não há como saber se importa
sem importar. Então o que entra no repositório é o export do que de fato
rodou, e a especificação de nós acima é o que permite reconstruí-lo se o
export se perder.

## Duas armadilhas já conhecidas desta camada

- **O estado do n8n é SQLite em `hostPath` do node5.** `strategy: Recreate` e
  uma réplica só: duas réplicas corromperiam o arquivo. Isso também quer dizer
  que **o fluxo não sobrevive a `destruir.sh`**, só ao stop/start do lab.
- **O dono da instância é definido por ambiente** e volta ao valor do manifesto
  a cada start do pod. Trocar a senha pela UI não persiste. É proposital no lab
  (estado determinístico) e seria armadilha em produção. O NodePort **30678**
  fica alcançável pela internet enquanto o lab roda, com `admin`/`admin` — não
  é credencial para nada que importe.
