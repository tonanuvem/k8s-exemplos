# Requisito e manifesto parcial (trecho de ticket interno)

O time de plataforma pediu que o serviço `cobranca` passe a rodar no cluster do
laboratório com as mesmas garantias que os outros serviços já têm. O serviço é
uma API HTTP sem estado, escuta na porta 8080 e responde `/healthz` em menos de
50 ms quando está saudável. A imagem publicada é
`registry.interno/cobranca:1.4.2`.

O que o ticket exige, em lista:

- duas réplicas, em nós diferentes, para que a perda de um nó não derrube o
  serviço inteiro;
- limite de memória de 512 MiB e pedido de 256 MiB, porque o nó tem 16 GiB e
  precisa caber junto com os pods de inferência;
- pedido de 100 milicores de CPU e nenhum limite de CPU, decisão tomada depois
  de medir que o limite causava throttling em rajada;
- a variável de ambiente `BANCO_URL` vinda de um Secret já existente chamado
  `cobranca-segredos`, chave `banco_url`;
- readiness apontando para `/healthz` na 8080, com 5 segundos de espera inicial;
- rótulo `app: cobranca` no pod, porque o Service que já existe seleciona por
  esse rótulo.

O manifesto começou a ser escrito e parou no meio:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: cobranca
  namespace: servicos
spec:
  replicas: 2
  selector:
    matchLabels:
      app: cobranca
  template:
    metadata:
      labels:
        app: cobranca
    spec:
      containers:
        - name: cobranca
          image: registry.interno/cobranca:1.4.2
          ports:
            - containerPort: 8080
          # resources, env e readinessProbe faltando
      # a regra de espalhamento falta
```

Observações do revisor que ficaram no ticket: o `selector.matchLabels` tem de
casar com os rótulos do template, senão a API recusa o objeto na validação; e o
campo `affinity` fica em `spec.template.spec`, no mesmo nível de `containers`,
não dentro do container — foi o erro da última tentativa. O namespace
`servicos` já existe e o Secret também.
