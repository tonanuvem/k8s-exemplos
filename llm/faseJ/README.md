# Fase J -- o reuso de prefixo

**O que se mede.** Tres perguntas da rota assincrona compartilham o mesmo
anexo. Na ordem padrao vem agrupadas e o llama-server reaproveita o prefixo ja
processado. `EMBARALHAR=1` quebra o agrupamento. A diferenca entre as duas
rodadas e o valor do reuso -- se a ordem em que a fila entrega os itens muda a
vazao da triagem.

## A primeira medicao nao valeu

A Fase J da fila rodou as 10:41Z de 03/12, **logo depois da Fase I**
(10:18-10:41Z), nos mesmos llama-servers. O embaralhamento quebrou a ordem,
mas nao o cache: os prefixos das duas paginas ja estavam no servidor desde a
Fase I. A rodada "de controle" saiu **70% mais rapida** que a referencia.

Uma rodada de controle que sai mais rapida que o caso base nao e um resultado
surpreendente, e um instrumento medindo outra coisa. Mediu o cache que deveria
ter esvaziado. Em `medicoes/2026-12-03/` para registro, **nao use**.

## A medicao que vale: `medicoes/2026-12-03-frio/`

Os dois bracos partindo de cache vazio (`scale 0` -> `scale N` no motor antes
de cada um), mesma sessao, mesmos nos. Reiniciar e scale-a-zero e **nao**
`rollout restart`: o motor-rapido tem 2 replicas com antiafinidade obrigatoria
por no, e um rolling update precisa de um no livre para o pod novo antes de
derrubar o velho -- com os nos ocupados trava em Pending.

Braco B (frio + embaralhado) completo: 13:40:55Z a 13:49:37Z.
Braco A (frio + agrupado) **perdido**: a sessao do lab expirou no meio dele.
Como linha de base usa-se a Fase I-v2 (10:18Z), que tambem comecou com os
motores recem-subidos -- e, como se ve abaixo, a sessao nao andou.

## O resultado

| motor | replicas | base (agrupado) | embaralhado | |
| :--- | ---: | ---: | ---: | :--- |
| quatro (4B)   | 1 | 71,7 itens/h | **71,4** | -0,4% -- **nao mudou** |
| rapido (1,7B) | 2 | 153,8 itens/h | **111,1** | **-27,8%** |

A previsao registrada em `PREVISAO.md` dizia que os dois cairiam cerca de um
terco. Acertou o 1,7B (previ ~105, faixa 95-115; deu 111,1) e **errou o 4B**,
que previ em ~45 e nao se moveu.

## Por que o 4B nao se moveu: o teto e `prefixos x replicas`

O erro da previsao foi supor que embaralhar faz **todo** item pagar prefill.
Nao faz. O cache do llama-server guarda mais de um prefixo ao mesmo tempo, e a
bateria tem so **dois anexos distintos** (`comentarios-rede.md` em pag-01/02/03
e `email-recebido.md` em pag-04/05). Entao o prefill se paga uma vez por
prefixo, **em qualquer ordem**. A ordem decide apenas *quais* itens pagam.

Os TTFT do braco B mostram isso item por item:

| motor | pagaram prefill | vieram do cache | teto |
| :--- | :--- | :--- | ---: |
| quatro | pag-04 (57,7 s), pag-02 (68,2 s) | pag-03, pag-01, pag-05 (5-8 s) | 1 x 2 = **2** |
| rapido | pag-04, pag-03, pag-02, pag-05 (21-26 s) | pag-01 (3,0 s) | 2 x 2 = **4** |

Cada motor bateu exatamente no seu teto. O 4B tem **uma** replica: os dois
prefixos entram no cache dela e os outros tres itens sao gratis -- igualzinho
ao caso agrupado, que tambem paga dois. Vazao identica.

O 1,7B tem **duas** replicas, e cada pod tem o seu proprio cache. O kube-proxy
espalha os pedidos, entao o mesmo prefixo precisa ser carregado nos dois pods:
2 replicas x 2 prefixos = 4 pagamentos, e foi o que pagou. Agrupado, os
pedidos consecutivos do mesmo anexo tem chance de cair no mesmo pod e a conta
fica menor; embaralhado, nao.

**A licao, que nao e a que eu esperava medir:** replicar a rota assincrona
*reduz* a eficacia do cache de prefixo, porque fragmenta o cache. Duas
replicas do 1,7B rendem menos que o dobro de uma quando os itens compartilham
anexo. E escalar a rota assincrona horizontalmente nao e de graca: cada
replica nova recomeca o cache do zero.

## O controle do controle

Dois indicadores tinham de ficar parados, e ficaram:

- **Rota sincrona** (prompt de ~60 tokens, sem anexo, nada a reusar):
  `quatro` 7->7, 7->8, 15->15, 9->9, 25->25 s; `rapido` 4->5, 5->5, 8->8,
  5->5, 7->6 s. **Nenhum item saiu do piso de 2 s.**
- Por isso a queda de 27,8% no 1,7B assincrono e do prefixo, e nao da sessao
  do lab tendo ficado mais lenta debaixo do experimento.

## O que ficou faltando

A sessao do lab expirou as ~13:52Z, no meio do braco A. Ficaram no EBS do
master, em `/home/ec2-user/resultados-fase-J-frio/`:

- os JSON por resposta, com `cached_tokens` -- a **evidencia direta** do
  mecanismo, que aqui esta inferida do TTFT;
- o `resultados.csv`, o `consolidado.jsonl` e a avaliacao de qualidade.

O que esta em `medicoes/2026-12-03-frio/braco-B-itens.txt` foi lido do log da
corrida e sustenta a conclusao de vazao, que depende de relogio e TTFT. Para
recuperar o resto, religar o lab e copiar a pasta antes de qualquer `apply`.

Para refazer o braco A: `sh faseJ-frio.sh` (no master) ja faz os dois bracos.
