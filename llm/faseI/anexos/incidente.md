# Relato de incidente 2026-11-14 (para resumo)

Às 9h12 o monitoramento abriu alerta de indisponibilidade do serviço de
autenticação. As requisições de login passaram a responder 504 e o painel
mostrou a fila de conexões do banco de dados cheia. O time de plantão foi
acionado às 9h14 e começou a investigar pela hipótese mais comum nesse tipo de
alerta, que é pico de tráfego.

O tráfego, no entanto, estava 8% abaixo da média para uma sexta-feira de manhã.
Às 9h31 a investigação mudou de direção depois que alguém notou que a fila do
banco tinha enchido de forma gradual desde as 6h40, e não de repente — o
comportamento não era de pico, era de vazamento. Às 9h48 a origem foi
localizada: uma mudança publicada na véspera às 18h20 trocou a biblioteca de
acesso ao banco e, na configuração nova, o pool de conexões deixou de devolver
a conexão ao pool quando a transação terminava em erro. Cada erro de login
consumia uma conexão para sempre.

A mudança foi revertida às 9h55 e o serviço voltou a responder normalmente às
9h58, depois do reinício dos pods, que era necessário para esvaziar os pools já
vazados. A duração total da indisponibilidade percebida pelos usuários foi de
46 minutos, atingindo cerca de 11 mil tentativas de login.

Três coisas atrasaram o diagnóstico. A primeira foi o alerta: ele avisou de
indisponibilidade, não de saturação de pool, e por isso o plantão começou pela
hipótese errada. A segunda foi a ausência de métrica de conexões em uso por
pod; havia só o total agregado do banco, que não distingue vazamento de
demanda. A terceira foi o fato de a mudança ter sido publicada às 18h20 da
véspera, fora do horário em que alguém acompanha o efeito — o vazamento rodou a
noite inteira com tráfego baixo e só estourou quando o volume da manhã chegou.

As ações acordadas foram quatro. Exportar a métrica de conexões em uso por pod
e criar alerta sobre ela com limite de 80% do pool. Revisar a configuração nova
da biblioteca para devolver a conexão em qualquer caminho de saída, com teste
que cubra o caminho de erro. Mover a janela de publicação para antes das 16h.
E incluir no runbook do serviço a pergunta "a fila encheu de repente ou
devagar?", porque foi ela que redirecionou a investigação.

Nenhum dado de usuário foi perdido ou exposto. O relatório foi fechado em
17/11 com as quatro ações atribuídas e prazo de duas semanas.
