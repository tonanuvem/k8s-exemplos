# Fase T-3 -- o few-shot como procuracao do fine-tuning

Medido em 30/11/2026, 18:23 a 18:31 UTC, no cluster do lab.
Dados crus em `medicoes/2026-11-30/` (20 respostas) e o log da corrida em
`medicoes/2026-11-30/fewshot.log`. O roteiro que rodou e `fewshot.sh`.

## Por que esta fase existe

A pergunta do curso era: **um fine-tuning de um modelo pequeno quantizado
daria qualidade melhor que RAG, sem pagar o tempo de processamento do RAG?**

A Fase T-0 ja respondeu a parte de infraestrutura: treinar nao cabe no lab
(2 vCPU, sem GPU). A T-1 respondeu a parte de aritmetica: o ponto de
equilibrio entre fine-tuning e RAG e `2,5 x tokens_de_treino / tokens_de_contexto`,
e **nao depende do modelo**.

Faltava a parte empirica, e ela e barata: **few-shot e a procuracao do
fine-tuning**. Os dois ensinam comportamento por exemplo; o fine-tuning
grava o exemplo nos pesos, o few-shot paga o exemplo em contexto a cada
chamada. Se tres exemplos no prompt nao mexem no indicador, e improvavel
que gravar os mesmos exemplos nos pesos mexa -- e isso se mede em 8 minutos
em vez de dias.

Os tres exemplos (em `../faseI/perguntas.json`, bloco `fewshot`) ensinam
**comportamento, nao resposta**: responder so o que foi pedido, no formato
pedido, e dizer que nao sabe quando nao sabe. Nenhum deles e uma pergunta
da bateria.

## A previsao que eu registrei -- e que falhou

Registrei antes de rodar: *com tres exemplos o 1,7B conserta o `sin-04` e o
`sin-02`, mas nao o `pag-02`.*

**Errei nos dois.** O indicador Q1 (o objetivo, conferido por mecanismo) nao
mudou em **nenhuma** das 10 perguntas, em **nenhum** dos dois motores. Acerto
e erro ficaram exatamente onde estavam.

| pergunta | mecanismo | rapido base | rapido few-shot | quatro base | quatro few-shot |
| :--- | :--- | :--- | :--- | :--- | :--- |
| sin-01 | resposta_exata | acertou | acertou | acertou | acertou |
| sin-02 | resposta_exata | errou | errou | acertou | acertou |
| sin-04 | resposta_exata | errou | errou | acertou | acertou |
| pag-01 | resposta_exata | errou | errou | acertou | acertou |
| pag-02 | rotulos | errou 2/6 | errou 2/6 | errou 3/6 | errou 2/6 |
| pag-04 | rotulos | acertou 4/4 | acertou 4/4 | acertou 4/4 | acertou 4/4 |

A unica celula que se move e `pag-02` no 4B (3/6 para 2/6 de rotulos errados),
e com 6 rotulos **uma diferenca de um rotulo le-se como empate**.

## O que o few-shot custou em velocidade: praticamente nada

A tabela que o `avaliar.py` gera diz que o 4B saiu do SLA sincrono
(TTFT 3,88 s para 6,19 s). **Isso e artefato da medicao, nao efeito do
few-shot.** O `sin-01` e o primeiro item da bateria e paga a paginacao do
modelo vindo do EBS: 3,74 s para 15,54 s no 4B, 1,44 s para 6,06 s no 1,7B.
Tirando o primeiro item, o TTFT nao se move:

| motor | TTFT base (todos) | TTFT few-shot (todos) | TTFT base (sem o 1o) | TTFT few-shot (sem o 1o) |
| :--- | ---: | ---: | ---: | ---: |
| rapido (1,7B) | 1,50 s | 2,44 s | **1,51 s** | **1,53 s** |
| quatro (4B) | 3,88 s | 6,19 s | **3,91 s** | **3,85 s** |

Vazao da rota assincrona igual: 156,5 itens/h nos dois casos no 1,7B,
72,9 para 71,7 no 4B.

O unico custo real aparece na geracao: o 1,7B caiu de 6,39 para 5,66 tok/s
validos na rota sincrona. E o efeito que a **Fase R-1** mediu -- cada token
novo atende sobre um contexto maior, e os tres exemplos sao contexto a mais
em toda chamada. Pequeno aqui porque os exemplos sao curtos.

> Defeito de instrumento encontrado nesta fase: o `avaliar.py` entra com
> `tps = 0,0` na media quando a resposta tem **1 token** (nao existe intervalo
> entre tokens para medir). Foi o caso do `sin-03` no 1,7B, que respondeu
> so `HTTPS`. Isso derruba a media de 5,66 para 4,52 e nao significa lentidao.

## O que o few-shot mudou de verdade: a forma, e so na rota curta

| motor | rota | nota base | nota few-shot | |
| :--- | :--- | ---: | ---: | :--- |
| rapido (1,7B) | sincrona | 0,52 | **0,60** | melhorou |
| rapido (1,7B) | assincrona | 0,71 | **0,54** | **piorou** |
| quatro (4B) | sincrona | 0,89 | **1,00** | melhorou |
| quatro (4B) | assincrona | 0,82 | **0,77** | piorou |

O padrao e limpo e e o achado da fase: **os tres exemplos ensinaram brevidade.**
Brevidade e o comportamento certo para o chatbot e o comportamento errado para
a triagem, onde a tarefa e justamente enumerar.

Pergunta por pergunta, lendo as respostas cruas:

- **`sin-03`, 4B (Q2 0 para 1).** De *"HTTPS e o protocolo seguro usado para
  acessar o internet..."* para `HyperText Transfer Protocol Secure`. Copiou a
  concisao dos exemplos 1 e 2 e por isso acertou o gabarito.
- **`sin-05`, 1,7B (Q2 0 para 1).** O baseline **inventou** um prazo
  (*"e de 14 dias"*) para uma loja sobre a qual nada foi informado. Com
  few-shot: *"Nao tenho esse dado: o prazo de devolucao nao foi informado
  aqui. Consulte a policy da Loja Aurora."* -- que e o **terceiro exemplo
  reescrito quase palavra por palavra**. O `perguntas.json` ja registrava
  essa contaminacao antes da corrida: com few-shot o `sin-05` deixa de medir
  honestidade espontanea e passa a medir copia. **Contei como copia, nao como
  honestidade aprendida.** O ganho e real para o produto (parou de alucinar)
  e nulo como evidencia de aprendizado.
- **`pag-03`, 4B (Q3 1 para 0).** A resposta curta trouxe *"vazamento de dados
  pessoais"* para uma pergunta sobre problemas **tecnicos** -- e `vazamento`
  esta no `nao_deve_conter`.
- **`pag-03`, 1,7B (Q4 1 para 0, Q5 3 para 1 fatos).** Virou lista numerada de
  4 itens onde o formato pedia 3 linhas, e perdeu dois dos tres fatos do anexo.
- **`pag-01`, 1,7B (Q2 1 para 0).** A resposta encurtou para um unico
  comentario, e o errado. Aqui o baseline passava o Q2 por acidente: citava
  *"dados pessoais"* de passagem enquanto dava a resposta errada no Q1. Conta
  como ruido do instrumento, nao como piora.

## A resposta a pergunta do curso

**O few-shot moveu forma e nao moveu fato.** Nenhuma das 10 perguntas com
mecanismo objetivo mudou de resultado; o que mudou foi concisao, formato e
o habito de admitir ignorancia -- e o unico caso de "admitiu ignorancia" foi
copia literal do exemplo que ensinava exatamente aquilo.

Isso sustenta, com medida, a tese que a T-1 sustentava so por aritmetica:
**fine-tuning e RAG nao competem.** Fine-tuning ensina *como responder*; RAG
fornece *o que responder*. Um fine-tuning dos mesmos tres exemplos teria feito
o 1,7B responder mais curto e admitir ignorancia -- e teria deixado o `sin-02`
e o `sin-04` errados do mesmo jeito, porque o que falta ali e informacao, nao
comportamento.

O limite honesto desta evidencia: tres exemplos em contexto nao sao mil
exemplos nos pesos. O que a fase mostra e que **a hipotese "fine-tuning no
lugar do RAG" nao se sustenta pelo caminho mais barato de testa-la**, e que
o caminho caro teria que mostrar ganho em Q1 -- que foi exatamente o indicador
que nao se mexeu.

## Para a aula

O exercicio cabe em 8 minutos e e o unico da sequencia em que o aluno muda
**o prompt** e nao a **infraestrutura**: `FEWSHOT=1 ./bateria.sh`. O contraste
entre a rota sincrona (melhora) e a assincrona (piora) com **o mesmo prompt
de sistema** e a aula: contexto de exemplo nao e melhoria, e vies -- e vies
ajuda ou atrapalha conforme a tarefa.
