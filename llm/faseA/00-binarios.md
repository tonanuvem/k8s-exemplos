# De onde vêm os binários

As imagens oficiais `ghcr.io/ggml-org/llama.cpp:server` e `:full` **não têm
RPC**: só `llama-server` e `llama`, sem `ggml-rpc-server` e sem
`libggml-rpc.so`. A flag `--rpc` aparece no `--help` porque está no parser de
argumentos, mas o backend não está compilado. Verificado nas duas imagens.

Os binários da release do GitHub **têm**:

```
llama-b12818/ggml-rpc-server
llama-b12818/libggml-rpc.so
llama-b12818/llama-server
```

Então o padrão aqui é: `initContainer` baixa
`llama-b12818-bin-ubuntu-x64.tar.gz` num `emptyDir`, e o container roda o
binário de lá com `LD_LIBRARY_PATH` apontando para o mesmo diretório.

A imagem base continua sendo a oficial `:server` — não pelos binários dela,
mas pelas **bibliotecas de sistema**: o `ggml-rpc-server` precisa de
`libgomp.so.1`, que não existe no `ubuntu:24.04` puro (testado: falha com
`error while loading shared libraries`).

**Rank e coordenador usam o mesmo build (`b12818`) de propósito:** o protocolo
RPC do llama.cpp não garante compatibilidade entre builds diferentes.
