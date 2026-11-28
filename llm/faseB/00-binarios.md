# Fase B -- de onde vem o binario do distributed-llama

Na Fase A os binarios vinham prontos de uma release do llama.cpp. Aqui nao da:
**o distributed-llama nao publica binario nenhum.** A release v0.17.1 traz so o
codigo-fonte, e nao existe imagem de container oficial. Entao compila-se.

## Por que compilar dentro do cluster, e nao uma imagem pronta

O `Makefile` do projeto usa:

```
CXXFLAGS = -std=c++11 -Werror -Wformat -Werror=format-security
CXXFLAGS += -march=native -mtune=native
```

`-march=native` quer dizer "otimize para o processador que esta compilando".
Um binario gerado numa maquina mais nova pode morrer com SIGILL na mais velha,
por usar uma instrucao que ela nao tem. Como o ganho em CPU vem justamente de
AVX2/AVX-512, tirar o `-march=native` para ter portabilidade seria desistir do
que estamos medindo.

A saida: um `initContainer` compila **no proprio no** onde o pod vai rodar, e
guarda o resultado em `/models/dllama/v0.17.1/` daquele no. Assim:

- o binario e sempre nativo do no que o executa;
- a compilacao acontece uma vez por no -- o initContainer sai na hora se o
  arquivo ja existe, entao restart de pod nao recompila;
- nada depende de um registry externo com build nosso.

O preco e ~3 a 5 min de compilacao na primeira subida de cada no (2 vCPU),
em paralelo nos 4 nos.

## Por que a MESMA imagem no initContainer e no container

`gcc:14.2.0-bookworm` nos dois. O binario e ligado dinamicamente contra a
`libstdc++` da imagem que compilou; rodar num `debian:bookworm` puro (libstdc++
do GCC 12) pode falhar por ABI. Usando a mesma imagem nos dois lugares o
problema nao existe, e a imagem ja esta no no de qualquer forma.

E a mesma logica da Fase A ("mesmo build nas duas pontas"), por um motivo mais
forte ainda: aqui o root e os workers trocam **tensores** num protocolo binario
proprio, sem negociacao de versao.

## Cuidado conhecido

O cache em `/models/dllama/v0.17.1/` e por no e nao guarda o modelo de CPU com
que foi compilado. Se o tipo de instancia mudar (`instance_type` no Terraform)
sem recriar os nos, o binario cacheado pode ficar errado para a maquina nova.
Nesse caso, apagar o cache:

```
/models/dllama/v0.17.1/
```
