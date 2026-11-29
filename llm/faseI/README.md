# Fase I — qualidade: o 1,7B responde, mas responde certo?

A [Fase G](../faseG/README.md) recomendou réplicas de `Qwen3-1.7B` para a sala
de aula **por relógio**: 23,48 tok/s agregados. Mas relógio não é acerto, e o
1,7B tem 1,7 bilhão de parâmetros contra 30 bilhões do candidato seguinte. Esta
fase é a única que pode derrubar aquela recomendação, e tudo que vem depois —
roteamento, turma, custo — depende de qual motor fica na rota principal.

| | |
| :--- | :--- |
| o gabarito | [`perguntas.json`](perguntas.json) — 6 perguntas de semente, fecha em 30 |
| os anexos de uma página | [`anexos/`](anexos/) — 3 textos fixos e versionados |
| quem calcula os indicadores | [`avaliar.py`](avaliar.py) |
| quem conduz a bateria | [o n8n](../n8n/README.md) |
| as previsões registradas | [`../PLANO.md`](../PLANO.md#fase-i--qualidade-o-17b-responde-mas-responde-certo) |

## A pergunta tem uma página, e isso é desenho

As Fases A a H mediram prompt curto (45 a 98 tokens) e prompt longo (~2.000,
que são 3 páginas). O longo fechou a questão: **3 páginas custam 2 min 26 s e
12 páginas custam 24 min** — caso de uso fora do alcance desta infraestrutura.

Então aqui o prompt é **sempre ~650 tokens, uma página**, em todas as três
famílias. Duas consequências:

- **o prefill vira constante em vez de variável de confusão.** Diferença entre
  famílias passa a ser diferença de tarefa, não de tamanho. Por isso até as
  perguntas de conceito carregam anexo: sem ele seriam curtas e incomparáveis;
- **o anexo controlado torna possível medir alucinação** (ver Q5 abaixo), que é
  o indicador mais interessante do conjunto e que não existiria com pergunta
  curta.

O prompt montado é sempre
`"/no_think " + anexo + "\n\n" + pergunta + "\n\n" + formato.instrucao`.
O tamanho real vem do motor em `prompt_tokens`, nunca estimado — os anexos
foram escritos para cair em 650 ± 10% e **o primeiro resultado confirma ou
manda ajustar**. A estimativa local (0,65 palavra por token, do
[`medir.sh`](../medir.sh)) dá 685, 640 e ~550 tokens, e o de código deve contar
mais que a estimativa porque YAML tokeniza pior que prosa.

## Os três anexos e as três famílias

| família | anexo | a pergunta pede | indicadores que pesam |
| :--- | :--- | :--- | :--- |
| `conceito` | [`afinidade.md`](anexos/afinidade.md) — documentação sobre `podAntiAffinity` | explicar o que o texto diz | Q2, Q3, Q5 |
| `codigo` | [`deployment-parcial.md`](anexos/deployment-parcial.md) — ticket com requisitos e manifesto incompleto | completar o manifesto | **Q1**, Q4, checagens de estrutura |
| `resumo` | [`incidente.md`](anexos/incidente.md) — relato de incidente | resumir / extrair as ações | **Q5**, Q4 |

Os anexos são prosa técnica realista, não texto sintético repetido: o
[`medir.sh`](../medir.sh) usa texto repetido porque para medir prefill só
importa o número de tokens, mas para medir **qualidade** o conteúdo é o
gabarito.

## O esquema de uma pergunta

```json
{
  "id": "cod-01",
  "familia": "codigo",
  "anexo": "anexos/deployment-parcial.md",
  "pergunta": "Complete o manifesto atendendo a todos os itens do ticket.",
  "formato": "yaml",
  "dry_run": true,
  "deve_conter": ["memory: 512Mi", "secretKeyRef", "podAntiAffinity"],
  "nao_deve_conter": ["apiVersion: v1", "kind: Pod"],
  "checagens_yaml": [
    { "igual":   { "caminho": "spec.replicas", "valor": 2 } },
    { "ausente": "spec.template.spec.containers.0.resources.limits.cpu" },
    { "existe":  "spec.template.spec.affinity.podAntiAffinity" }
  ],
  "fidelidade": null
}
```

**`checagens_yaml` existe porque `nao_deve_conter` não dá conta de tudo.** O
ticket pede *nenhum limite de CPU*, e isso não é uma substring: `cpu:` aparece
legitimamente no `requests`. A checagem navega o YAML parseado e verifica a
ausência no caminho exato. Foi o primeiro item que escrevi errado neste
arquivo — `"cpu: "` em `nao_deve_conter` reprovaria toda resposta correta.

## Os indicadores

Velocidade e qualidade estão definidos em
[`../PLANO.md`](../PLANO.md#os-indicadores). O que vale registrar aqui é a
mecânica dos três que não são óbvios.

### Q5, fidelidade ao anexo — o teste de alucinação

Cada fato e a armadilha trazem **marcas**: substrings distintivas, e o item
conta se **qualquer** marca aparece.

```json
"fidelidade": {
  "fatos": [
    { "nome": "topologyKey e um rotulo de no",
      "marcas": ["rotulo de no", "rotulo do no", "kubernetes.io/hostname"] }
  ],
  "armadilha": { "nome": "podAntiAffinity move o pod quando o rotulo do no muda",
      "marcas": ["move o pod", "e movido", "reavalia", "despeja", "realoca"] }
}
```

**A armadilha é um fato verdadeiro sobre o assunto que foi deliberadamente
retirado do anexo.** Afirmá-la não é erro de conhecimento: é prova de que o
modelo respondeu de memória em vez de ler o texto. É o teste de alucinação
mais barato que existe, e só funciona porque o anexo é controlado e versionado.

### Q6, degeneração — e por que é veto

5-grama repetido mais de 3×, ou resposta cortada no meio. Resposta degenerada
vale **zero na pergunta inteira**, qualquer que seja o resto: uma resposta que
entra em loop não é "parcialmente correta", é inútil.

### A nota composta, e quando ela não vale

Média ponderada dos indicadores **aplicáveis**: Q1 0,35 · Q2 0,25 · Q5 0,20 ·
Q4 0,10 · Q3 0,10, renormalizada quando um não se aplica (Q1 só existe em
`codigo`, Q5 só em `conceito` e `resumo`).

A nota **só serve para ordenar**; toda decisão cita o indicador cru. E quando
um indicador aplicável não pôde ser avaliado, a linha sai marcada
`nota_parcial=1` — na família `codigo` sem `kubectl` isso quer dizer perder
35% do peso, e a nota **sobe artificialmente**. O relatório conta quantas são.

## Como rodar

A bateria é conduzida pelo [n8n](../n8n/README.md) e grava um arquivo por
resposta. Depois:

```bash
python3 avaliar.py --resultados /models/n8n/resultados/I
```

Saem `resultados.csv`, `resultados.md` e `consolidado.jsonl` no mesmo
diretório. O `avaliar.py` precisa de `kubectl` com acesso ao cluster (para Q1)
e de PyYAML (para as `checagens_yaml`); sem eles **os campos ficam vazios, não
zero** — a regra que vem do [`consolidar.py`](../fila/consolidar.py) da fila.

## O que o teste do próprio `avaliar.py` já encontrou

Rodei o script contra 12 respostas sintéticas — 6 boas, 6 ruins — antes de
rodar contra modelo nenhum. Dois defeitos apareceram, e os dois eram do tipo
que teria virado conclusão publicada:

1. **O `kubectl` da estação é anterior ao 1.18**, onde `--dry-run` ainda era
   booleano. `--dry-run=server` falhava com `invalid argument`, o script lia
   `returncode != 0` e marcava **toda resposta boa como recusada pelo
   servidor** — Q1 = 0 para o modelo que acertou tudo. Agora erro de ambiente
   (ferramenta velha, cluster inalcançável, sem credencial) sai como *não
   avaliado*, e só erro de validação de verdade sai como zero.
2. **A armadilha compartilha vocabulário com a resposta certa.** A primeira
   versão media mordida por sobreposição de palavras-chave, e a resposta
   correta do `30B` — que cita `podAntiAffinity` e `rotulo de no` porque o
   anexo cita — foi acusada de ter mordido. Daí as marcas distintivas.

Com os dois corrigidos, as respostas boas sintéticas pontuam 0,96 a 1,00 e as
ruins 0,31 a 0,52, com Q5 pegando as duas armadilhas mordidas e o veto do Q6
pegando o loop. **Isso valida o instrumento, não os modelos** — nenhum modelo
foi medido ainda.

## Orçamento e previsão

| | relógio |
| :--- | ---: |
| 30 perguntas em 4 réplicas de `Qwen3-1.7B` | 31 min |
| 30 perguntas em `Qwen3-30B-A3B` TP | 51 min |
| 6 perguntas em `gpt-oss-120b` (teto de referência) | 34 min |
| juiz A/B só nos empates (~10 pares) | 19 min |
| **total** | **~2 h 15 min** |

A bateria roda **agrupada por anexo**, não embaralhada: dez perguntas
compartilham o mesmo anexo e, se o reuso de prefixo funcionar, isso é relógio
de graça. O ganho é o que a [Fase J](../PLANO.md#fase-j--prefill-a-única-alavanca-sobre-o-custo-que-domina)
mede, comparando com uma rodada embaralhada — ou seja, esta bateria **é** a
carga do experimento de prefill.

**Previsão registrada antes de medir:** o 1,7B empata em `resumo`, perde pouco
em `conceito` e **falha em `codigo`** (Q1 < 50% contra > 90% do 30B). E, mais
arriscada: **o 1,7B morde a armadilha mais que o 30B**, porque modelo pequeno
recorre mais à memória quando o anexo não responde.

## O que falta

As 24 perguntas restantes e dois anexos a mais (um por família extra), seguindo
este mesmo esquema. A semente de 6 existe para que o instrumento possa ser
validado e o fluxo do n8n possa ser montado **antes** de alguém gastar duas
horas de lab escrevendo perguntas.
