# Fase J -- previsao registrada ANTES de medir

Escrito em 2026-12-03T13:52Z, com o braco B ja rodando e nenhum numero dele
lido. Commitado antes da medicao de proposito: previsao que se escreve depois
de ver o resultado nao e previsao.

## O que a Fase J mede

Tres perguntas da rota assincrona compartilham o mesmo anexo de uma pagina.
Na ordem padrao elas vem agrupadas, e o llama-server reaproveita o prefixo ja
processado: a segunda e a terceira nao pagam o prefill do anexo. `EMBARALHAR=1`
quebra o agrupamento. A diferenca entre as duas rodadas e o valor do reuso de
prefixo, e nada mais.

## Por que esta rodada e a valida

A Fase J de 03/12 rodou as 10:41Z, logo depois da Fase I (10:18-10:41Z), nos
MESMOS llama-servers. O embaralhamento quebrou a ordem, mas o cache do
servidor ainda tinha os prefixos das paginas da Fase I. A rodada "de controle"
saiu **70% mais rapida** que a referencia -- o oposto do previsto. Mediu
cache, nao mediu controle.

Agora os dois bracos partem de cache vazio (`scale 0` -> `scale N` no motor
antes de cada um), na mesma sessao, nos mesmos nos.

## Linha de base (Fase I-v2, frio + agrupado, medida as 10:18Z)

| motor | relogio dos itens de pagina | media | itens/hora |
| :--- | :--- | ---: | ---: |
| rapido (1,7B) | 36, 21, 12, 33, 15 s | 23,4 s | **153,8** |
| quatro (4B)   | 83, 37, 27, 77, 27 s | 50,2 s | **71,7** |

A assinatura do reuso esta visivel na propria linha de base: 36 -> 21 -> 12 e
83 -> 37 -> 27, decrescentes. O primeiro item de cada anexo paga o prefill; os
seguintes nao. Os dois itens caros de cada motor (33 e 36 s no 1,7B; 77 e 83 s
no 4B) sao os dois que pagam prefill cheio.

## Previsao

Embaralhado, cada item de pagina cai depois de um anexo diferente, entao
**todos** pagam prefill cheio. O custo de um item passa a ser o do item que
hoje paga prefill:

| motor | media prevista | itens/hora previstos | faixa |
| :--- | ---: | ---: | :--- |
| rapido (1,7B) | ~34 s | **~105** | 95 a 115 |
| quatro (4B)   | ~80 s | **~45**  | 40 a 52 |

Ou seja: a vazao assincrona do 1,7B cai **cerca de 1/3** (153,8 -> ~105), e a
do 4B cai **cerca de 37%** (71,7 -> ~45).

A previsao original da fila dizia "100 a 120 itens/hora" para o 1,7B. Esta
previsao e a mesma, agora derivada item por item em vez de estimada.

### O que NAO deve mudar

- **Rota sincrona.** O prompt sincrono tem ~60 tokens e nenhum anexo: nao ha
  prefixo que valha reusar. Os relogios de `sin-*` devem ficar iguais dentro
  do piso de 2 s. Se mudarem, o que mudou foi o lab, nao o prefixo.
- **Qualidade.** A ordem nao muda a resposta. `Q1 objetivo` deve bater
  item por item com a linha de base. Se nao bater, a comparacao inteira esta
  medindo outra coisa.

Esses dois sao o controle do controle: eles dizem se o experimento isolou o
prefixo ou se a sessao do lab andou debaixo dele.
