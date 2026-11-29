# Afinidade e antiafinidade de pods (trecho de documentação interna)

O agendador do Kubernetes decide em qual nó cada pod vai rodar. Por padrão ele
espalha os pods pelos nós disponíveis conforme a capacidade declarada em
`requests`, mas sem nenhuma garantia de que duas réplicas do mesmo Deployment
fiquem em nós diferentes. Em um cluster pequeno isso acontece com frequência:
duas réplicas caem no mesmo nó e a perda daquele nó derruba as duas.

O campo `affinity` do `podSpec` existe para expressar essas preferências. Ele
tem três subcampos, e os três são avaliados no momento do agendamento, nunca
depois: `nodeAffinity`, que fala de rótulos do nó; `podAffinity`, que atrai o
pod para onde já há pods de um certo rótulo; e `podAntiAffinity`, que afasta o
pod de onde já há pods de um certo rótulo.

O `podAntiAffinity` é o que resolve o problema das réplicas empilhadas. Ele
precisa de dois dados para funcionar: um `labelSelector`, que diz de quais pods
se quer distância, e um `topologyKey`, que diz o que conta como "mesmo lugar".
O `topologyKey` é um rótulo de nó: com `kubernetes.io/hostname` o
espalhamento é por máquina; com `topology.kubernetes.io/zone` é por zona de
disponibilidade. Sem o `topologyKey` a regra não tem significado, e por isso o
campo é obrigatório.

Cada regra pode ser exigida ou preferida.
`requiredDuringSchedulingIgnoredDuringExecution` é exigência: se o agendador
não encontrar um nó que a satisfaça, o pod fica `Pending`.
`preferredDuringSchedulingIgnoredDuringExecution` é preferência com peso de 1 a
100: o agendador tenta, e se não der, agenda do mesmo jeito. A escolha entre as
duas é uma decisão de disponibilidade: exigência protege melhor contra a perda
de um nó, e deixa o Deployment travado quando há menos nós que réplicas.

O sufixo `IgnoredDuringExecution` dos dois nomes é literal e costuma
surpreender: a regra vale no agendamento e é ignorada depois. Se os rótulos do
nó mudarem com o pod já rodando, nada acontece — o pod não é movido nem
reavaliado. Mover pod por mudança de rótulo exigiria despejo, que o agendador
não faz por conta própria.

Há um custo de agendamento que cresce com o cluster: cada regra de
antiafinidade obriga o agendador a comparar o pod candidato com os pods já
presentes em cada nó elegível. A documentação oficial recomenda cautela com
antiafinidade exigida em clusters de centenas de nós. Em cluster pequeno o
custo é irrelevante.

Uma alternativa mais recente para o caso específico de espalhar réplicas é
`topologySpreadConstraints`, que declara um desvio máximo aceitável entre
domínios em vez de uma proibição. Ela cobre bem o caso de espalhamento
uniforme; antiafinidade continua necessária quando a regra é sobre pods de
outro Deployment, não sobre as réplicas do próprio.
