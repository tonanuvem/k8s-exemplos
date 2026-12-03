# Registros dos fluxos do n8n -- 03/12/2026

O que os quatro fluxos gravaram quando foram construidos e testados. Nao sao
medicao de fase: sao a **evidencia crua** dos numeros citados no
[README](../../README.md), gravados pelo proprio n8n no esquema de sempre.

Vieram de `/models/rotas/resultados/` no disco do node5, copiados antes de
destruir o lab -- o SQLite e os resultados do n8n vivem em `hostPath` e **nao
sobrevivem ao destroy**.

- `sincrona/` -- o no `Gravar` que faltava no `chat-sincrono`, agora gravando.
  `chat-20261203T191620` e o primeiro registro que a rota sincrona deixou em
  todo o projeto.
- `bateria/` -- `sin-01` e `sin-02` no `1.7B`, conduzidos **pelo n8n**. Antes
  disto nenhuma medicao havia passado por ele.
  O `sin-02` respondeu "30 minutos." para "quantos minutos tem uma hora e
  meia?": errado, e consistente com o Q1 de 0,33 do `1.7B`. O fluxo gravou
  como resposta normal, que e o correto -- quem julga e o `avaliar.py`.
- `comparar/` -- quatro pares direto/rag. Em todos, sem busca o `1.7B` inventa
  **14 dias** e com busca responde **21 dias**, que e o que o corpus diz. O
  preco do RAG esta no mesmo registro: 37 contra 227 tokens de prompt. E o
  relogio do caminho rag cai de 11,08 s no primeiro par para 4,31 s no
  terceiro: cache de prefixo, o mesmo efeito que a Fase J mede.
- `assincrona/` -- duas tarefas da fila com
  `"erro": "sem resposta do motor"`. Erro **legitimo**: o `motor-esperto` nao
  estava neste cluster. Ficam como exemplo de erro bem classificado, que e o
  que o painel agrupa.

Os pares `comparar-*-direto` e `comparar-*-rag` de 19:38 e 19:41 tem
`"motor": ""` no caminho rag -- sao de antes de eu separar `motor_api` de
`motor`, e e por isso que a grade do painel saiu com 6 linhas para 7
resultados. Guardados assim de proposito: o defeito faz parte do registro.
