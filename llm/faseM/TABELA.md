# Fase M -- custo da rota assincrona

Preco: r5.large a US$ 0.1260/hora, us-east-1 (US East, N. Virginia), consultado em 2026-12-02.
Publicado pela AWS em 2026-12-01T19:55:09Z.

| motor | nos | relogio/item | **nos x relogio** | **relativo** | US$/item | tok/s | US$/1M tokens |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rapido | 1 | 23.0 s | **23** | **1.0x** | 0.00081 | 6.42 | 5.45 |
| quatro | 1 | 49.4 s | **49** | **2.1x** | 0.00173 | 2.93 | 11.96 |
| quatorze | 1 | 149.2 s | **149** | **6.5x** | 0.00522 | 1.01 | 34.72 |
| esperto | 4 | 115.8 s | **463** | **20.1x** | 0.01621 | 4.79 | 29.20 |
| teto | 6 | 155.8 s | **935** | **40.6x** | 0.03272 | 1.66 | 126.51 |

**A coluna que nao depende de preco e a `nos x relogio`.** Ela e a
razao entre motores e vale em qualquer regiao e qualquer contrato,
porque todas as instancias sao do mesmo tipo. As duas colunas em
dolar valem na regiao e na data do precos.json, e so.
