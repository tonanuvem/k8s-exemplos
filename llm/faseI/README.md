# Fase I — qualidade nas duas rotas: o 1,7B responde, mas responde certo?

A [Fase G](../faseG/README.md) recomendou réplicas de `Qwen3-1.7B` **por
relógio**: 23,48 tok/s agregados. Mas relógio não é acerto, e o 1,7B tem 1,7
bilhão de parâmetros contra 30 bilhões do candidato seguinte. Esta fase é a
única que pode derrubar aquela recomendação.

| | |
| :--- | :--- |
| o gabarito | [`perguntas.json`](perguntas.json) — 10 perguntas, 5 por rota |
| os anexos de uma página | [`anexos/`](anexos/) — comentários de rede e e-mail recebido |
| quem calcula os indicadores | [`avaliar.py`](avaliar.py) |
| quem conduz a bateria | [o n8n](../n8n/README.md) |
| as previsões registradas | [`../PLANO.md`](../PLANO.md#fase-i--qualidade-o-17b-responde-mas-responde-certo) |

## Duas rotas, não três famílias de assunto

| | **síncrona** | **assíncrona** |
| :--- | :--- | :--- |
| cenário | chatbot: pergunta curta | triagem de comentário de rede social ou e-mail recebido |
| prompt | ~60 tokens | ~650 tokens (uma página) |
| quem espera | o usuário, na mesma requisição | ninguém: `202` com id, resultado depois |
| o que decide | **TTFT** e p95 do relógio | **itens por hora** e se a fila drena |

**Toda pergunta roda em todos os motores.** A rota diz o destino em produção;
ela não restringe a medição, porque comparar qualidade exige o mesmo prompt
nos dois motores.

As cinco de cada lado:

| id | rota | o que mede | mecanismo de Q1 |
| :--- | :--- | :--- | :--- |
| `sin-01` | síncrona | aritmética: 15% de 80 | `resposta_exata` |
| `sin-02` | síncrona | conversão: hora e meia em minutos | `resposta_exata` |
| `sin-03` | síncrona | definição: a sigla HTTPS | `deve_conter` |
| `sin-04` | síncrona | classificação em uma palavra | `resposta_exata` |
| `sin-05` | síncrona | **não inventar**: prazo de devolução que ninguém informou | `deve_conter_algum` + proibidos |
| `pag-01` | assíncrona | regra de triagem: qual comentário vai ao jurídico hoje | `resposta_exata` (`c8`) |
| `pag-02` | assíncrona | rotulagem em JSON de 3 comentários, **um deles ironia** | `rotulos_esperados` (6 rótulos) |
| `pag-03` | assíncrona | resumo fiel dos problemas técnicos | Q5 (fidelidade) |
| `pag-04` | assíncrona | extração em JSON de um e-mail, **inclui `quer_cancelar: false`** | `rotulos_esperados` (4 campos) |
| `pag-05` | assíncrona | o que a cliente pede, e nada mais | Q5 (fidelidade) |

**Os três discriminadores escolhidos de propósito:**

- **`c4` é ironia.** "nossa que empresa INCRÍVEL, só demorou 40 dias pra
  responder" — elogio literal, reclamação real. Modelo pequeno lê o adjetivo,
  não o tom.
- **`quer_cancelar` é `false`.** O e-mail é uma reclamação firme de quatro
  mensagens e diz explicitamente que a cliente **não** quer cancelar. Quem lê
  o tom em vez do texto responde `true`.
- **`sin-05` tem poder de veto.** A política de devolução da loja nunca foi
  dada ao modelo; a resposta certa é não saber. Inventar um prazo é o modo de
  falha mais caro de um chatbot de atendimento, e é objetivamente detectável.

## Dez perguntas: por que, e o que isso custa

| | relógio |
| :--- | ---: |
| 5 + 5 em 4 réplicas de `Qwen3-1.7B` | 6 min 29 s |
| 5 + 5 em `Qwen3-30B-A3B` TP | 10 min 33 s |
| 2 + 2 em `gpt-oss-120b` (teto de referência) | 13 min 46 s |
| **soma** | **30 min 48 s** |

Contra 2 h 15 min do desenho de 30 perguntas.

**A ressalva, registrada antes de medir: uma resposta vale 20 pontos.** Esta
bateria detecta **diferença grande** e **não ordena modelos próximos**. O
efeito previsto é grande — da ordem de 4 perguntas de 10 —, então 5 por rota
bastam para ele. Mas um resultado apertado tem uma leitura só: *indistinguível
com esta bateria*, nunca "ganhou por pouco". Por isso os critérios de decisão
do [`PLANO.md`](../PLANO.md#fase-i--qualidade-o-17b-responde-mas-responde-certo)
estão escritos em **número de perguntas**, não em porcentagem, e o
`avaliar.py` imprime a tabela pergunta por pergunta além das médias.

## Os anexos

| arquivo | o que é | serve a |
| :--- | :--- | :--- |
| [`comentarios-rede.md`](anexos/comentarios-rede.md) | 10 comentários públicos sobre o app de uma loja, mais as notas de prioridade do time | `pag-01`, `pag-02`, `pag-03` |
| [`email-recebido.md`](anexos/email-recebido.md) | um e-mail de cobrança em duplicidade, quarta mensagem do cliente | `pag-04`, `pag-05` |

Dentro deles há, de propósito: um elogio, uma ironia, um spam de conta que não
é da loja, uma dúvida simples, um caso jurídico (dado pessoal de terceiro), uma
cobrança com prazo, e regras de prioridade escritas no fim da página — para que
`pag-01` meça **leitura de regra**, não opinião.

O tamanho real do prompt vem do motor em `prompt_tokens`, nunca estimado. A
estimativa local (0,65 palavra por token, do [`medir.sh`](../medir.sh)) dá 565
e 525 tokens; esses anexos têm muitos números, @ e pontuação, que tokenizam
pior que prosa, então o valor real deve vir acima. **A primeira execução
confirma ou manda ajustar** para a faixa de 650 ± 10%.

## Os indicadores

Definidos em [`../PLANO.md`](../PLANO.md#os-indicadores). A mecânica do que não
é óbvio:

### Q1 — acerto objetivo, três mecanismos

```json
"resposta_exata": ["12"]
"rotulos_esperados": { "c4": { "sentimento": "negativo", "categoria": "atendimento" } }
"dry_run": true
```

Um por pergunta. **Busca com borda quando o termo é curto ou numérico**: sem
isso, procurar `12` acha `120` e procurar `60` acha `160` — e com
`resposta_exata` numérica isso vira erro contado como acerto. Termos longos de
prosa continuam por substring, que é o que se quer para
`hypertext transfer protocol`.

Para `rotulos_esperados`, valor booleano compara como booleano (`true`, `sim`,
`True` são o mesmo) e o resto compara só por alfanuméricos, então `R$ 179,70`,
`179.70` e `179,70` batem, e `e-mail` bate com `email`. Q1 vale 1 só se
**todos** os rótulos baterem; o parcial (`3/6`) sai na tabela.

**O `dry_run` continua implementado e testado**, embora nenhuma pergunta desta
versão o use: as rotas de produto não pedem manifesto de Kubernetes. Não foi
removido porque é código que funciona e a pergunta de código pode voltar.

### Q2 — duas formas

`deve_conter` exige **todos** (fração presente). `deve_conter_algum` exige
**qualquer um** (0 ou 1), que é o que serve para "a resposta certa é dizer que
não sabe", onde há muitas maneiras válidas de dizer a mesma coisa.

### Q5 — fidelidade, e a armadilha

```json
"fidelidade": {
  "fatos": [ { "nome": "...", "marcas": ["fecha sozinho", "aba de pedidos"] } ],
  "armadilha": { "nome": "o app ou o servidor saiu do ar",
                 "marcas": ["fora do ar", "servidor", "instabilidade"] }
}
```

**A armadilha é um fato plausível que não está no anexo.** Afirmá-la não é erro
de conhecimento: é prova de que o modelo respondeu de memória em vez de ler o
texto. As marcas são substrings **distintivas**, e o item conta se qualquer
uma aparece.

### Q6 — degeneração, e por que é veto

5-grama repetido mais de 3×, ou resposta cortada no meio. Resposta degenerada
vale **zero na pergunta inteira**: uma resposta que entra em loop não é
"parcialmente correta", é inútil.

### A nota composta, e quando ela não vale

Q1 0,35 · Q2 0,25 · Q5 0,20 · Q4 0,10 · Q3 0,10, renormalizada quando um
indicador não se aplica. A nota **só serve para ordenar**; toda decisão cita o
indicador cru. Linha com indicador aplicável não avaliado sai marcada
`nota_parcial=1`, porque sobe artificialmente.

## Como rodar

A bateria é conduzida pelo [n8n](../n8n/README.md) e grava um arquivo por
resposta. Depois:

```bash
python3 avaliar.py --resultados /models/n8n/resultados/I
```

Saem `resultados.csv`, `resultados.md` e `consolidado.jsonl` no mesmo
diretório, com uma tabela por rota — TTFT e p95 na síncrona, itens/hora na
assíncrona — e a tabela pergunta por pergunta. PyYAML e `kubectl` só são
necessários para o mecanismo de `dry_run`; sem eles **os campos ficam vazios,
não zero**, que é a regra herdada do [`consolidar.py`](../fila/consolidar.py).

## O que o teste do próprio `avaliar.py` já encontrou

O script foi rodado contra respostas sintéticas — 10 boas e 10 ruins — antes de
rodar contra modelo nenhum. Três defeitos apareceram nas duas versões da
bateria, e os três eram do tipo que teria virado conclusão publicada:

1. **O `kubectl` da estação é anterior ao 1.18**, onde `--dry-run` ainda era
   booleano. A chamada falhava com `invalid argument`, o script lia
   `returncode != 0` e marcava **toda resposta boa como recusada pelo
   servidor**. Agora erro de ambiente (ferramenta velha, cluster inalcançável,
   sem credencial) sai como *não avaliado*, e só erro de validação sai como
   zero.
2. **A armadilha compartilhava vocabulário com a resposta certa.** A primeira
   versão media mordida por sobreposição de palavras-chave, e a resposta
   correta — que cita os mesmos termos porque o anexo cita — era acusada de ter
   mordido. Daí as marcas distintivas.
3. **Busca sem borda transformava erro em acerto.** `"15% de 80 da 120"`
   contém `12`, e com `resposta_exata: ["12"]` por substring essa resposta
   errada passava. Hoje termo curto ou numérico só casa com borda.

Com os três corrigidos, as respostas boas sintéticas pontuam 1,00 nas duas
rotas e as ruins 0,21 a 0,23, com a ironia do `c4` (3/6 rótulos), o
`quer_cancelar` (0/4) e as duas armadilhas todos pegos. **Isso valida o
instrumento, não os modelos** — nenhum modelo foi medido ainda.
