# Fase I -- indicadores

20 respostas avaliadas, 2 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| quatro | 5 | 6.19 s |  ms/tok | 2.47 | 11.6 s | 7 / 8 / 19 | 19 s |  | fora |
| rapido | 5 | 2.44 s |  ms/tok | 4.52 | 6.2 s | 4 / 5 / 9 | 9 s |  | ok |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| quatro | 5 | 50.2 s | **71.7** | 25 / 35 / 81 | 2.4 s |  |
| rapido | 5 | 23 s | **156.5** | 13 / 21 / 33 | 2.39 s |  |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quatro | sincrona | 5 | 1 | 1.0 | 1 | 1 |  |  | 1 | **1.0** | **1.0** |
| quatro | assincrona | 5 | 0.67 | 1 | 0.67 | 1 | 3.5 | 0 | 1 | **0.77** | **0.82** |
| rapido | sincrona | 5 | 0.33 | 0.5 | 0.8 | 1 |  |  | 1 | **0.6** | **0.6** |
| rapido | assincrona | 5 | 0.33 | 0 | 0.67 | 0.8 | 2.5 | 0 | 1 | **0.54** | **0.57** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | quatro | rapido |
| :--- | :--- | ---: | ---: |
| pag-01 | resposta_exata | acertou | errou |
| pag-02 | rotulos | errou 2/6 | errou 2/6 |
| pag-03 |  | sem Q1 | sem Q1 |
| pag-04 | rotulos | acertou 4/4 | acertou 4/4 |
| pag-05 |  | sem Q1 | sem Q1 |
| sin-01 | resposta_exata | acertou | acertou |
| sin-02 | resposta_exata | acertou | errou |
| sin-03 |  | sem Q1 | sem Q1 |
| sin-04 | resposta_exata | acertou | errou |
| sin-05 |  | sem Q1 | sem Q1 |

Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria
detecta diferenca grande e NAO ordena modelos proximos. Diferenca de
uma pergunta le-se como empate.


## Guardas

- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): **0**
- respostas com erro registrado: **0**
- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): **0**
- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis com nota completa): **0**
