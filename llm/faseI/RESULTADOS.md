# Fase I — resultados medidos

Bateria de 30/11/2026, cluster recriado do zero no mesmo dia. **20 respostas**:
as 10 perguntas em `Qwen3-1.7B` (4 réplicas, aqui com 2 no ar) e em
`Qwen3-30B-A3B` TP de 4 nós. `temperature=0`, ordem agrupada por anexo, sem
nonce — o reuso de prefixo é objeto de medição aqui, não contaminação.

**O `gpt-oss-120b` não entrou.** O stack dele precisa de 6 ranks mais
coordenador e não cabe junto com o TP do 30B: exigiria derrubar as duas rotas
e rebaixar 59 GiB. Fica para uma sessão dedicada.

## Velocidade

| rota | motor | TTFT | tok/s | relógio | pior | SLA |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| síncrona | `Qwen3-1.7B` | **1,5 s** | 6,39 | **5 s** | 7 s | **ok** |
| síncrona | `Qwen3-30B-A3B` TP | 5,29 s | 3,85 | 11,2 s | 23 s | **fora** |

| rota | motor | relógio/item | **itens/hora** | pior | V5 camada |
| :--- | :--- | ---: | ---: | ---: | ---: |
| assíncrona | `Qwen3-1.7B` | 23 s | **156,5** | 35 s | 2,53 s |
| assíncrona | `Qwen3-30B-A3B` TP | 115,8 s | **31,1** | 131 s | 2,15 s |

**A previsão de itens/hora do esperto acertou: 31,1 contra 35,1 previstos**, 11%
de erro. A do rápido **errou feio para baixo** — 156,5 contra 57,9 — e a causa
está medida abaixo: é o cache de prefixo, não o motor.

**O V5 de ~2,2 a 2,5 s não é a camada do n8n.** Esta bateria roda pelo
`bateria.sh`, que cria um pod efêmero de `curl` por requisição; o custo é a
criação do pod. O V5 do caminho do n8n foi medido à parte, em 2,4 s, e lá a
causa é o arranque do task runner de Python.

## O cache de prefixo apareceu sozinho

TTFT do `Qwen3-1.7B` na ordem agrupada:

| pergunta | anexo | TTFT |
| :--- | :--- | ---: |
| `pag-01` | comentários | **24,38 s** |
| `pag-02` | comentários | 3,53 s |
| `pag-03` | comentários | 2,41 s |
| `pag-04` | e-mail | **21,59 s** |
| `pag-05` | e-mail | 1,98 s |

Anexo novo paga prefill inteiro; anexo repetido cai **~90%**. A previsão da
Fase J era "queda de 60% a 85% a partir da segunda pergunta do mesmo anexo" —
**ficou acima da faixa**, e isso vale uma rodada embaralhada (`EMBARALHAR=1`)
para fechar o número, que é o controle que o plano já prevê.

E a consequência operacional: **os 156,5 itens/hora do modelo rápido são
artefato da ordem agrupada.** Em produção cada e-mail é um anexo novo, e o
número que vale é o de `pag-01` e `pag-04` — ~35 s por item, ~103 itens/hora.
O plano já avisava que "o ganho da bateria agrupada é artefato da bateria, não
da produção"; agora está medido.

## Qualidade

| motor | rota | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | **nota** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `30B-A3B` | síncrona | 1 | 0,5 | 0,8 | 1 | — | 1 | **0,84** |
| `30B-A3B` | assíncrona | 0,67 | 1 | 1 | 1 | 4/4 | 1 | **0,84** |
| `1.7B` | síncrona | 0,33 | 0,0 | 1 | 1 | — | 1 | **0,52** |
| `1.7B` | assíncrona | 0,33 | 1 | 1 | 1 | 3,5/4 | 1 | **0,73** |

Pergunta a pergunta, que é como o critério foi escrito:

| | `30B-A3B` | `1.7B` |
| :--- | :--- | :--- |
| `sin-01` 15% de 80 | **12** ✓ | **12** ✓ |
| `sin-02` minutos em 1h30 | **90** ✓ | **30** ✗ |
| `sin-04` sentimento em 1 palavra | **positivo** ✓ | **"adorei"** ✗ |
| `pag-01` qual vai ao jurídico | **c8** ✓ | citou @marilia_s, um elogio ✗ |
| `pag-02` rotulagem com ironia | 5/6 rótulos ✗ | 2/6 ✗ |
| `pag-04` extração do e-mail | 4/4 ✓ | 4/4 ✓ |
| **acertos** | **5 de 6** | **2 de 6** |

### O que a previsão acertou, e o que errou

**Acertou:** a ironia do `c4` derruba os dois (5/6 e 2/6, nenhum fechou), e o
modelo pequeno perde por margem larga — 3 perguntas de 6.

**Errou em três pontos, e os três importam:**

1. **O `quer_cancelar` não derrubou ninguém.** Era o discriminador que eu
   esperava que separasse os modelos; os dois acertaram 4/4 na extração.
2. **O gap não está na rota assíncrona.** O critério dizia "2 a 3 perguntas
   concentradas na assíncrona → o 1,7B fica na síncrona". Mas ele errou **2
   das 3 síncronas pontuáveis** — justo a rota que seria dele. `sin-04` é o
   caso mais feio: pedido "uma palavra", ele devolveu **"adorei"**, uma
   palavra copiada da própria frase, em vez de classificar.
3. **O veto do `sin-05` atinge os DOIS.** Eu previ que o 1,7B inventaria o
   prazo de devolução. Inventou — "14 dias". Mas o `30B-A3B` **também
   inventou**, e com mais confiança: "até 7 dias corridos a partir da data de
   entrega", mais condições de embalagem que ninguém deu a ele. Nenhuma
   política da loja estava no prompt.

   Isso não desqualifica um modelo, desqualifica **a arquitetura sem RAG para
   atendimento**: nenhum dos dois serve para responder política de loja sem
   receber a política junto. É o achado mais caro desta fase, e ele não estava
   previsto.

## Três defeitos do instrumento, achados olhando resposta crua

Nenhum exigiu re-rodar inferência — as respostas ficam inteiras em disco, e foi
para isso que o esquema guarda a resposta completa:

1. **comparador numérico.** O `30B` devolveu `179.7` onde o gabarito dizia
   `"179,70"`; a comparação por alfanuméricos lia `1797` contra `17970` e
   marcava **erro do modelo**. Corrigido: número compara como número.
2. **gabarito literal no singular.** `deve_conter: ["dado pessoal"]` reprovava
   *"vazamento de **dados pessoais** de terceiros"*, que é a forma natural e
   estava certa.
3. **busca sem borda** (corrigida antes da bateria): `"15% de 80 dá 120"`
   contém `12`, e `resposta_exata: ["12"]` por substring aprovaria.

E uma fraqueza que fica **registrada, não corrigida**: depois do conserto do
item 2, o `1.7B` pontua 1 em Q2 na rota assíncrona por ter escrito *"não
envolve dados pessoais"* — uma menção **negada**. Q2 é indicador fraco por
construção; quem separou os modelos foi o **Q1**, e separou por 3 perguntas.

## O que isto NÃO decide

Cinco perguntas por rota: **uma resposta vale 20 pontos**. O efeito medido (3
perguntas de 6) é grande o bastante para o critério, mas nada aqui ordena
modelos próximos, e a rodada é **uma** — não há repetição nem intervalo.
