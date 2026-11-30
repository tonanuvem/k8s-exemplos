#!/bin/sh
# Roda NO MASTER, destacado. Espera a R-1 do esperto fechar e so entao dispara
# a Fase T-3 -- duas baterias ao mesmo tempo contaminariam as duas.
set -u
echo "### esperando a R-1 do esperto terminar"
while [ "$(ls "$HOME/resultados-fase-R"/ctx-esperto-*.json 2>/dev/null | wc -l)" -lt 4 ]; do
  sleep 30
done
echo "### R-1 do esperto fechou em $(date -Is)"
sleep 20

echo
echo "######## FASE T-3: few-shot no Qwen3-1.7B -- $(date -Is)"
cd "$HOME/llm/faseI" || exit 1
SAIDA="$HOME/resultados-fase-T" FEWSHOT=1 MOTORES=rapido sh bateria.sh

echo
echo "######## FASE T-3: few-shot no Qwen3-4B -- $(date -Is)"
SAIDA="$HOME/resultados-fase-T" FEWSHOT=1 MOTORES=quatro sh bateria.sh

echo
echo "######## T-3 terminou -- $(date -Is)"
ls "$HOME/resultados-fase-T"/*.json | wc -l
