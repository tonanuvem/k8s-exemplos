# Medições cruas

Uma pasta por bateria, com **a resposta inteira de cada modelo a cada
pergunta** — não só os indicadores.

Isto não é arquivo morto. Na bateria de 30/11/2026, três defeitos do
instrumento foram encontrados **relendo estas respostas** e corrigidos sem
re-rodar uma única inferência:

- o comparador lia `179.7` e `"179,70"` como valores diferentes e marcava
  erro **do modelo**;
- o gabarito pedia `"dado pessoal"` e reprovava *"dados pessoais"*, que é a
  forma natural e estava certa;
- a busca sem borda aprovaria `"15% de 80 dá 120"` para o gabarito `"12"`.

Sem a resposta crua, os três teriam virado conclusão publicada sobre os
modelos. Com ela, o `avaliar.py` pode ser corrigido e re-executado de graça.

| pasta | o que é |
| :--- | :--- |
| `2026-11-30/` | Fase I, 20 respostas: `Qwen3-1.7B` e `Qwen3-30B-A3B` TP, `temperature=0`, ordem agrupada por anexo. Leitura em [`../RESULTADOS.md`](../RESULTADOS.md) |
