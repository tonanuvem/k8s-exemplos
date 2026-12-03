# Fase I -- indicadores

10 respostas avaliadas, 1 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| quatorze | 5 | 13.45 s | 316.46 ms/tok | 0.85 | 29.2 s | 18 / 22 / 66 | 66 s | 0.0% | fora |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| quatorze | 5 | 149.2 s | **24.1** | 54 / 99 / 265 | 1.56 s | 0.0% |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quatorze | sincrona | 5 | 1 | 0.5 | 0.8 | 1 |  |  | 1 | **0.84** | **0.8** |
| quatorze | assincrona | 5 | 0.67 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.82** | **0.93** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | quatorze |
| :--- | :--- | ---: |
| pag-01 | resposta_exata | acertou |
| pag-02 | rotulos | errou 4/6 |
| pag-03 |  | sem Q1 |
| pag-04 | rotulos | acertou 4/4 |
| pag-05 |  | sem Q1 |
| sin-01 | resposta_exata | acertou |
| sin-02 | resposta_exata | acertou |
| sin-03 |  | sem Q1 |
| sin-04 | resposta_exata | acertou |
| sin-05 |  | sem Q1 |

Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria
detecta diferenca grande e NAO ordena modelos proximos. Diferenca de
uma pergunta le-se como empate.


## Guardas

- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): **0**
- respostas com erro registrado: **0**
- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): **0**
- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis com nota completa): **0**
