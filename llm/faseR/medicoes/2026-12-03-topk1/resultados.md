# Fase I -- indicadores

3 respostas avaliadas, 1 motores, 1 rota(s).
Campo vazio = nao avaliado. Nunca preenchido por conta.

## Rota sincrona (chatbot) -- o usuario espera

SLA proposto: TTFT <= 5 s e p95 do relogio <= 30 s.

| motor | n | V1 TTFT | V2 prefill | V3 tok/s | V4 relogio | V4 min/med/max | V7 p95 | V9 raciocinio | SLA |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | :--- |
| rag_rapido | 3 | 3.62 s | 26.07 ms/tok | 7.4 | 8.67 s | 7 / 8 / 11 | 11 s | 0.0% | ok |

## Qualidade

| motor | rota | n | Q1 objetivo | Q2 gabarito | Q3 sem erro | Q4 formato | Q5 fidelidade | mordeu armadilha | Q6 saudavel | **nota** | **criterios** |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rag_rapido | sincrona | 3 | 1 | 0 | 0.67 |  |  |  | 1 | **0.67** | **** |

### Pergunta por pergunta (Q1 objetivo)

| pergunta | mecanismo | rag_rapido |
| :--- | :--- | ---: |
| rag-01 | resposta_exata | acertou |
| rag-02 | resposta_exata | acertou |
| rag-03 |  | sem Q1 |

Com 5 perguntas por rota, UMA resposta vale 20 pontos: esta bateria
detecta diferenca grande e NAO ordena modelos proximos. Diferenca de
uma pergunta le-se como empate.


## Guardas

- respostas com raciocinio VAZADO PARA O TEXTO (deveria ser 0): **0**
- respostas com erro registrado: **0**
- Q1 nao avaliado (mecanismo existe mas nao deu para rodar): **0**
- notas PARCIAIS (faltou um indicador aplicavel, nao comparaveis com nota completa): **0**
