# Fase I -- indicadores

30 respostas avaliadas, 3 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| esperto | 5 | 5.29 s |  ms/tok | 3.85 | 11.2 s | 7 / 9 / 23 | 23 s |  | fora |
| quatro | 5 | 3.88 s |  ms/tok | 2.89 | 12.2 s | 7 / 9 / 24 | 24 s |  | ok |
| rapido | 5 | 1.5 s |  ms/tok | 6.39 | 5 s | 4 / 4 / 7 | 7 s |  | ok |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| esperto | 5 | 115.8 s | **31.1** | 105 / 116 / 131 | 2.15 s |  |
| quatro | 5 | 49.4 s | **72.9** | 27 / 36 / 81 | 2.21 s |  |
| rapido | 5 | 23 s | **156.5** | 12 / 21 / 35 | 2.53 s |  |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| esperto | sincrona | 5 | 1 | 0.5 | 0.8 | 1 |  |  | 1 | **0.84** | **0.8** |
| esperto | assincrona | 5 | 0.67 | 1 | 1 | 1 | 4 | 0 | 1 | **0.84** | **0.97** |
| quatro | sincrona | 5 | 1 | 0.5 | 1 | 1 |  |  | 1 | **0.89** | **0.9** |
| quatro | assincrona | 5 | 0.67 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.82** | **0.9** |
| rapido | sincrona | 5 | 0.33 | 0.0 | 1 | 1 |  |  | 1 | **0.52** | **0.6** |
| rapido | assincrona | 5 | 0.33 | 1 | 0.67 | 1 | 3.5 | 0 | 1 | **0.71** | **0.73** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | esperto | quatro | rapido |
| :--- | :--- | ---: | ---: | ---: |
| pag-01 | resposta_exata | acertou | acertou | errou |
| pag-02 | rotulos | errou 5/6 | errou 3/6 | errou 2/6 |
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
