# Fase I -- indicadores

6 respostas avaliadas, 1 motores, 2 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| teto | 1 | 59.41 s |  ms/tok | 1.9 | 83 s | 83 / 83 / 83 | 83 s |  | fora |

## Rota assincrona (triagem) -- ninguem espera

TTFT nao entra: medir o primeiro token numa rota em que a resposta
chega depois e medir o que nao importa. O que decide e vazao.

| motor | n | V4 relogio por item | **itens/hora** | V4 min/med/max | V5 camada | V9 raciocinio |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| teto | 5 | 218.2 s | **16.5** | 121 / 219 / 317 | 2.34 s |  |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| teto | sincrona | 1 |  | 0 | 1 | 1 |  |  | 1 | **0.44** | **0.5** |
| teto | assincrona | 5 | 1 | 1 | 1 | 1 | 3.5 | 0 | 1 | **0.97** | **0.95** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | teto |
| :--- | :--- | ---: |
| pag-01 | resposta_exata | acertou |
| pag-02 | rotulos | acertou 6/6 |
| pag-03 |  | sem Q1 |
| pag-04 | rotulos | acertou 4/4 |
| pag-05 |  | sem Q1 |
| sin-05 |  | sem Q1 |

Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria
detecta diferenca grande e NAO ordena modelos proximos. Diferenca de
uma pergunta le-se como empate.


## Guardas

- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): **0**
- respostas com erro registrado: **0**
- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): **0**
- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis com nota completa): **0**
