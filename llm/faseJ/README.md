# Fase J -- o reuso de prefixo

**O que se mede.** Tres perguntas da rota assincrona compartilham o mesmo
anexo. Na ordem padrao vem agrupadas e o `llama-server` reaproveita o prefixo
ja processado; `EMBARALHAR=1` quebra o agrupamento. A diferenca entre as duas
rodadas e o valor do reuso -- se a ordem em que a fila entrega os itens muda a
vazao da triagem.

Medicao valida: **`medicoes/2026-12-03-frio/`**, os dois bracos partindo de
cache vazio. A primeira tentativa nao valeu; ver o fim deste arquivo.

## O resultado

| motor | replicas | A: agrupado | B: embaralhado | |
| :--- | ---: | ---: | ---: | :--- |
| quatro (4B)   | 1 | 72,0 itens/h  | **71,4**  | -0,8% -- **nao mudou** |
| rapido (1,7B) | 2 | 153,8 itens/h | **111,1** | **-27,8%** |

A previsao registrada em [`PREVISAO.md`](PREVISAO.md), commitada antes de
medir, dizia que os dois cairiam cerca de um terco. Acertou o 1,7B (previ
~105, faixa 95-115; deu 111,1) e **errou o 4B**, que previ em ~45 e nao se
moveu.

## Por que: o teto e `prefixos distintos x replicas`

O erro da previsao foi supor que embaralhar faz **todo** item pagar prefill.
Nao faz. O cache do `llama-server` guarda mais de um prefixo ao mesmo tempo, e
a bateria tem so **dois anexos distintos** (`comentarios-rede.md` em
pag-01/02/03 e `email-recebido.md` em pag-04/05). O prefill se paga uma vez
por prefixo **por replica** -- e a ordem decide apenas *quais* itens pagam.

`cached_tokens` mede isso direto, sem inferir nada de latencia:

| motor | replicas | prefills agrupado | prefills embaralhado | teto |
| :--- | ---: | :--- | :--- | ---: |
| quatro | 1 | **2** (pag-01, pag-04) | **2** (pag-02, pag-04) | 1 x 2 = 2 |
| rapido | 2 | **2** (pag-01, pag-04) | **4** (pag-02, 03, 04, 05) | 2 x 2 = 4 |

O 4B pagou **dois nos dois bracos**. Embaralhar trocou *quem* paga -- pag-01
no agrupado, pag-02 no embaralhado -- e nao *quantos*. Vazao identica, e e por
isso que o -0,8% nao e "quase nada": e exatamente nada, com a causa medida.

O 1,7B pagou **dois agrupado e quatro embaralhado**. Agrupado, os pedidos
consecutivos do mesmo anexo caem no mesmo pod com frequencia suficiente para
que dois prefills bastem. Embaralhado, cada anexo tem de ser carregado nos
**dois** pods, porque cada um tem o seu proprio cache e o kube-proxy espalha.

Os `cached_tokens` do braco B, item por item:

```
pag-01-quatro  prompt=790  cached=734   relogio=26s
pag-02-quatro  prompt=828  cached=  0   relogio=96s
pag-03-quatro  prompt=775  cached=734   relogio=23s
pag-04-quatro  prompt=703  cached=  0   relogio=79s
pag-05-quatro  prompt=680  cached=642   relogio=28s

pag-01-rapido  prompt=790  cached=734   relogio=14s
pag-02-rapido  prompt=828  cached=  0   relogio=43s
pag-03-rapido  prompt=775  cached=  0   relogio=35s
pag-04-rapido  prompt=703  cached=  0   relogio=33s
pag-05-rapido  prompt=680  cached=  0   relogio=37s
```

Quem acerta o cache reusa **93 a 94%** do prompt (734 de 790) e o relogio cai
de 96 s para 23 s no 4B. O ganho por item e enorme; o que o experimento mostra
e que a **ordem** quase nao o governa.

## A licao, que nao e a que eu ia medir

**Replicar a rota assincrona fragmenta o cache de prefixo.** Duas replicas do
1,7B rendem menos que o dobro de uma quando os itens compartilham anexo: cada
replica recomeca o cache do zero e tem de pagar o prefill de cada prefixo por
conta propria. O 4B, com uma replica, e **imune** a ordem.

Isso tensiona a recomendacao da Fase G ("uma replica por no"), que foi medida
na rota **sincrona**, onde o prompt tem ~60 tokens e nao ha prefixo que valha
reusar. Na rota assincrona com anexo compartilhado a conta e outra, e a decisao
de escalar horizontalmente precisa contar o prefill perdido.

Para a aula isso rende um exercicio melhor que o previsto: pedir a previsao
("embaralhar deve piorar, certo?"), medir, e descobrir que depende de quantas
replicas a rota tem.

## O controle do controle

Dois indicadores tinham de ficar parados, e ficaram:

| motor | sin-01 | sin-02 | sin-03 | sin-04 | sin-05 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| quatro | 7->7 s | 7->8 s | 14->15 s | 9->9 s | 26->25 s |
| rapido | 4->5 s | 5->5 s | 7->8 s | 5->5 s | 7->6 s |

A rota sincrona tem prompt de ~60 tokens e nenhum anexo: nao ha prefixo a
reusar, entao embaralhar nao pode mexer nela. **Nenhum dos dez itens saiu do
piso de 2 s.** Por isso a queda de 27,8% no 1,7B assincrono e do prefixo, e
nao da sessao do lab tendo ficado mais lenta debaixo do experimento.

**Qualidade:** sete das oito linhas da tabela de qualidade sao identicas entre
os dois bracos, e o **Q1 objetivo bate em todas as oito**. A unica diferenca
esta no 1,7B assincrono, cujo Q4 formato cai de 1 para 0,8 e leva a nota de
0,71 para 0,66 -- um item de cinco falhando uma checagem de formato.

Isso **nao** e efeito da ordem: o 1,7B e o modelo que esta no limite da tarefa
(Q1 de 0,33 nos dois bracos) e varia sozinho entre corridas. Com 5 perguntas
por rota, um item vale 20 pontos; a propria bateria avisa que diferenca de uma
pergunta se le como empate. O que a ordem nao fez foi mexer no acerto
objetivo, que e o indicador que sobrevive a troca de instrumento.

## De brinde, uma replicacao

O braco A foi medido as 18:29Z; a Fase I-v2, as 10:18Z, antes de as instancias
serem paradas e religadas pela expiracao da sessao.

| motor | Fase I-v2 (10:18Z) | braco A (18:29Z) |
| :--- | ---: | ---: |
| quatro | 71,7 itens/h | 72,0 |
| rapido | 153,8 itens/h | 153,8 |

Oito horas, um ciclo de stop/start das instancias no meio, e a vazao
assincrona volta dentro de 0,4%.

## Procedimento

```sh
sh bracoA.sh            # no master: esfria, roda o agrupado, avalia
python3 comparar-bracos.py <pasta-A> <pasta-B>
```

Esfriar e `scale 0` -> `scale N`, e **nao** `rollout restart`: o motor-rapido
tem 2 replicas com antiafinidade **obrigatoria** por no, e um rolling update
precisa de um no livre para o pod novo antes de derrubar o velho -- com os nos
ocupados, trava em `Pending`.

## A primeira tentativa nao valeu

A Fase J da fila rodou as 10:41Z, **logo depois da Fase I** (10:18-10:41Z),
nos mesmos `llama-server`. O embaralhamento quebrou a ordem, mas nao o cache:
os prefixos das duas paginas ja estavam no servidor desde a Fase I. A rodada
"de controle" saiu **70% mais rapida** que a referencia.

Rodada de controle mais rapida que o caso base nao e um resultado
surpreendente, e um instrumento medindo outra coisa. Em
`medicoes/2026-12-03/` para registro, **nao use**.

Um segundo tropeco, menor: a sessao do lab expirou as ~13:52Z no meio do
primeiro braco A, que ficou com 9 de 20 itens. Foi **descartado e refeito**,
nao retomado -- `bateria.sh` pula pergunta cujo arquivo ja existe, e os 11
restantes partiriam de um cache esvaziado no meio da corrida. Num braco cuja
medida E a continuidade de prefixo dentro da corrida, retomar mediria uma
terceira coisa. Em `medicoes/2026-12-03-frio/braco-A-parcial-descartado/`.
