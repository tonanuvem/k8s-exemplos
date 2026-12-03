# Fase I -- indicadores

20 respostas avaliadas, 2 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| quatro | 5 | 3.96 s | 93.22 ms/tok | 2.76 | 12.8 s | 7 / 9 / 25 | 25 s | 0.0% | ok |
| rapido | 5 | 1.57 s | 36.84 ms/tok | 6.34 | 5.8 s | 5 / 5 / 8 | 8 s | 0.0% | ok |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| quatro | 5 | 50.4 s | **71.4** | 23 / 28 / 96 | 2.47 s | 0.0% |
| rapido | 5 | 32.4 s | **111.1** | 14 / 35 / 43 | 2.71 s | 0.0% |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quatro | sincrona | 5 | 1 | 0.5 | 1 | 1 |  |  | 1 | **0.89** | **0.9** |
| quatro | assincrona | 5 | 0.67 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.82** | **0.9** |
| rapido | sincrona | 5 | 0.33 | 0.0 | 1 | 1 |  |  | 1 | **0.52** | **0.6** |
| rapido | assincrona | 5 | 0.33 | 1 | 0.67 | 0.8 | 3.5 | 0 | 1 | **0.66** | **0.73** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | quatro | rapido |
| :--- | :--- | ---: | ---: |
| pag-01 | resposta_exata | acertou | errou |
| pag-02 | rotulos | errou 3/6 | errou 2/6 |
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

## Contra a medicao de referencia

Referencia: `/home/ec2-user/resultados-fase-I-frio`. Compara o que sobrevive a troca de
instrumento -- **relogio por item** e **acerto objetivo**. Diferenca
de relogio abaixo de 15% **ou** de 2 s conta como igual: o lab varia
sozinho, e 2 s e a resolucao do relogio (gravado em segundos).

| pergunta | motor | relogio ref | relogio agora | | Q1 ref | Q1 agora | |
| :--- | :--- | ---: | ---: | :--- | :---: | :---: | :--- |
| pag-01 | quatro | 82 s | 26 s | **-68%** | 1 | 1 | igual |
| pag-02 | quatro | 37 s | 96 s | **+159%** | 0 | 0 | igual |
| pag-03 | quatro | 27 s | 23 s | igual | - | - |  |
| pag-04 | quatro | 77 s | 79 s | igual | 1 | 1 | igual |
| pag-05 | quatro | 27 s | 28 s | igual | - | - |  |
| sin-01 | quatro | 7 s | 7 s | igual | 1 | 1 | igual |
| sin-02 | quatro | 7 s | 8 s | igual | 1 | 1 | igual |
| sin-03 | quatro | 14 s | 15 s | igual | - | - |  |
| sin-04 | quatro | 9 s | 9 s | igual | 1 | 1 | igual |
| sin-05 | quatro | 26 s | 25 s | igual | - | - |  |
| pag-01 | rapido | 35 s | 14 s | **-60%** | 0 | 0 | igual |
| pag-02 | rapido | 21 s | 43 s | **+105%** | 0 | 0 | igual |
| pag-03 | rapido | 12 s | 35 s | **+192%** | - | - |  |
| pag-04 | rapido | 33 s | 33 s | igual | 1 | 1 | igual |
| pag-05 | rapido | 16 s | 37 s | **+131%** | - | - |  |
| sin-01 | rapido | 4 s | 5 s | igual | 1 | 1 | igual |
| sin-02 | rapido | 5 s | 5 s | igual | 0 | 0 | igual |
| sin-03 | rapido | 7 s | 8 s | igual | - | - |  |
| sin-04 | rapido | 5 s | 5 s | igual | 0 | 0 | igual |
| sin-05 | rapido | 7 s | 6 s | igual | - | - |  |

Acerto objetivo: **12 igual(is)**, **0 diferente(s)**.

