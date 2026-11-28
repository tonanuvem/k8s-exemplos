# Fase C — `Qwen3-8B` em 1 nó contra 4 nós

A pergunta de viabilidade do projeto: **distribuir vale a pena?** Mesmo modelo,
mesma janela (16k), mesmo binário, mesmo caminho de rede. A única diferença
entre os dois Deployments é `--rpc` e `-ngl`.

## Resposta: 4 nós compram 5 a 9%

| | 1 nó (`c1`) | 4 nós (`c4`) | |
| :--- | ---: | ---: | :--- |
| geração, prompt curto (46 tok) | 1,90 tok/s | **2,00 tok/s** | +5,3% |
| geração, 2.038 tokens | 1,32 tok/s | **1,44 tok/s** | +9,1% |
| prefill, prompt curto | **183 ms/token** | 251 ms/token | 4 nós **pior** |
| prefill, 2.038 tokens | **161 ms/token** | 174 ms/token | 4 nós **pior** |
| threads de cálculo | 2 | 8 | |

Execuções individuais:

```
c1 curto   tps 1.92 / 1.89 / 1.90      ttft 8.09 / 8.64 / 8.57 s
c1 longo   tps 1.32 / 1.31             ttft 327.62 / 327.62 s
c4 curto   tps 2.01 / 2.00 / 2.00      ttft 13.09 / 10.37 / 10.41 s
c4 longo   tps 1.44 / 1.44             ttft 364.98 / 342.32 s
```

**Quatro vezes a CPU, de 5 a 9% mais geração, e prefill pior.** A previsão
registrada antes de medir dizia "~1,8–2,2 tok/s em 4 nós, e 1 nó próximo disso
ou melhor": saiu 2,00 contra 1,90, dentro da faixa e com os dois praticamente
empatados.

A conclusão é a desconfortável que a previsão já admitia:

> **Distribuir só se justifica quando o modelo não cabe.** RPC é um imposto
> pago pela RAM, não um ganho de velocidade. Para modelo que cabe num nó,
> distribuir é pior — perde no prefill e empata na geração.

E isso **não contradiz** as Fases A e B: lá o `Qwen3-30B-A3B` tem 17,0 GiB e
não cabe nos 14,3 GiB úteis de um `r5.large`. Distribuir não era a escolha
rápida, era a única. O que a Fase C mostra é que não se deve generalizar o
ganho de "4 nós" para casos em que há escolha.

## O argumento MoE, agora com três pontos

Comparando no mesmo prompt de ~2.035 tokens e mesma janela de 16k:

| modelo | ativos | arquivo | topologia | geração |
| :--- | ---: | ---: | :--- | ---: |
| `Qwen3-30B-A3B` | 3B | 17,0 GiB | 4 nós (PP) | **2,03 tok/s** |
| `Qwen3-8B` | 8B | 4,68 GiB | 4 nós | 1,44 tok/s |
| `Qwen3-8B` | 8B | 4,68 GiB | 1 nó | 1,32 tok/s |

O MoE de **30B é mais rápido que o denso de 8B**, sendo 3,6× maior em disco.
É o argumento central do plano deixando de ser aritmética: em CPU o que manda
são os **parâmetros ativos**, não o tamanho do arquivo. Um modelo que ocupa
3,6× mais RAM e responde 1,4× mais rápido só faz sentido sob essa régua.

## O que isso decide para a rota `simples`

A rota `simples` do Model Routing (assistente do n8n, classificação, extração)
deve rodar em **1 nó**, não no cluster. Não por economia: porque distribuir não
dá velocidade a um modelo que cabe, e custa prefill — que é justamente o que
mais pesa em prompt de sistema longo de agente.

Os 1,90 tok/s do `Qwen3-8B` em um nó ainda são lentos para um assistente
interativo. O próximo degrau para baixo na escada (4B, 1,7B) é o que precisa
ser medido, e pela mesma régua de ativos deve dar ~3,8 e ~9 tok/s.
