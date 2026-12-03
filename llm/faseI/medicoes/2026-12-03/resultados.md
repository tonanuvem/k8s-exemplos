# Fase I -- indicadores

30 respostas avaliadas, 3 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| quatorze | 5 | 13.67 s | 321.72 ms/tok | 0.85 | 29.4 s | 18 / 21 / 67 | 67 s | 0.0% | fora |
| quatro | 5 | 3.96 s | 93.22 ms/tok | 2.78 | 12.6 s | 7 / 9 / 25 | 25 s | 0.0% | ok |
| rapido | 5 | 1.53 s | 36.1 ms/tok | 6.21 | 5.8 s | 4 / 5 / 8 | 8 s | 0.0% | ok |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| quatorze | 5 | 151 s | **23.8** | 55 / 101 / 269 | 1.57 s | 0.0% |
| quatro | 5 | 50.2 s | **71.7** | 27 / 37 / 83 | 2.41 s | 0.0% |
| rapido | 5 | 23.4 s | **153.8** | 12 / 21 / 36 | 2.6 s | 0.0% |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quatorze | sincrona | 5 | 1 | 0.5 | 0.8 | 1 |  |  | 1 | **0.84** | **0.8** |
| quatorze | assincrona | 5 | 0.67 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.82** | **0.93** |
| quatro | sincrona | 5 | 1 | 0.5 | 1 | 1 |  |  | 1 | **0.89** | **0.9** |
| quatro | assincrona | 5 | 0.67 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.82** | **0.9** |
| rapido | sincrona | 5 | 0.33 | 0.0 | 1 | 1 |  |  | 1 | **0.52** | **0.6** |
| rapido | assincrona | 5 | 0.33 | 1 | 0.67 | 1 | 3.5 | 0 | 1 | **0.71** | **0.73** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | quatorze | quatro | rapido |
| :--- | :--- | ---: | ---: | ---: |
| pag-01 | resposta_exata | acertou | acertou | errou |
| pag-02 | rotulos | errou 4/6 | errou 3/6 | errou 2/6 |
| pag-03 |  | sem Q1 | sem Q1 | sem Q1 |
| pag-04 | rotulos | acertou 4/4 | acertou 4/4 | acertou 4/4 |
| pag-05 |  | sem Q1 | sem Q1 | sem Q1 |
| sin-01 | resposta_exata | acertou | acertou | acertou |
| sin-02 | resposta_exata | acertou | acertou | errou |
| sin-03 |  | sem Q1 | sem Q1 | sem Q1 |
| sin-04 | resposta_exata | acertou | acertou | errou |
| sin-05 |  | sem Q1 | sem Q1 | sem Q1 |

Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria
detecta diferenca grande e NAO ordena modelos proximos. Diferenca de
uma pergunta le-se como empate.


## Guardas

- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): **0**
- respostas com erro registrado: **0**
- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): **0**
- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis com nota completa): **0**

## Contra a medicao de referencia

Referencia: `/home/ec2-user/faseI/medicoes/2026-11-30-4b`. Compara o que sobrevive a troca de
instrumento -- **relogio por item** e **acerto objetivo**. Diferenca
de relogio abaixo de 15% conta como igual: o lab varia sozinho.

| pergunta | motor | relogio ref | relogio agora | | Q1 ref | Q1 agora | |
| :--- | :--- | ---: | ---: | :--- | :---: | :---: | :--- |
| pag-01 | quatro | 81 s | 83 s | igual | 1 | 1 | igual |
| pag-02 | quatro | 36 s | 37 s | igual | 0 | 0 | igual |
| pag-03 | quatro | 27 s | 27 s | igual | - | - |  |
| pag-04 | quatro | 76 s | 77 s | igual | 1 | 1 | igual |
| pag-05 | quatro | 27 s | 27 s | igual | - | - |  |
| sin-01 | quatro | 7 s | 7 s | igual | 1 | 1 | igual |
| sin-02 | quatro | 7 s | 7 s | igual | 1 | 1 | igual |
| sin-03 | quatro | 14 s | 15 s | igual | - | - |  |
| sin-04 | quatro | 9 s | 9 s | igual | 1 | 1 | igual |
| sin-05 | quatro | 24 s | 25 s | igual | - | - |  |
| pag-01 | rapido | 35 s | 36 s | igual | 0 | 0 | igual |
| pag-02 | rapido | 21 s | 21 s | igual | 0 | 0 | igual |
| pag-03 | rapido | 12 s | 12 s | igual | - | - |  |
| pag-04 | rapido | 33 s | 33 s | igual | 1 | 1 | igual |
| pag-05 | rapido | 14 s | 15 s | igual | - | - |  |
| sin-01 | rapido | 4 s | 4 s | igual | 1 | 1 | igual |
| sin-02 | rapido | 4 s | 5 s | **+25%** | 0 | 0 | igual |
| sin-03 | rapido | 6 s | 8 s | **+33%** | - | - |  |
| sin-04 | rapido | 4 s | 5 s | **+25%** | 0 | 0 | igual |
| sin-05 | rapido | 7 s | 7 s | igual | - | - |  |

Acerto objetivo: **12 igual(is)**, **0 diferente(s)**.

