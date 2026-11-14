#!/usr/bin/env bash
# Gobierno de los validadores QBFT. Funciona igual en modo local y en Docker (los puertos JSON-RPC
# de los validadores son los mismos en el host: validatorN → 127.0.0.1:854(5+N)).
#
#   ./qbft.sh validators                lista de validadores en el último bloque
#   ./qbft.sh vote add <dirección>      los validadores activos votan añadir esa dirección
#   ./qbft.sh vote remove <dirección>   ... o quitarla
#   ./qbft.sh pending                   votos pendientes de cada validador
#   ./qbft.sh discard <dirección>       retira el voto sobre esa dirección (hacerlo tras aplicarse)
#
# Un cambio se aplica cuando lo vota más de la mitad de los validadores actuales. Cada validador
# incluye su voto en un bloque que produce, así que tarda unos bloques en hacerse efectivo.
set -euo pipefail

rpc() {
  curl -s -m 3 -H 'Content-Type: application/json' \
    -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$1"
}

case "${1:-}" in
  validators)
    rpc 8545 qbft_getValidatorsByBlockNumber '["latest"]' | jq -r '.result[]'
    ;;
  vote)
    action="${2:?uso: qbft.sh vote <add|remove> <dirección>}"
    address="${3:?uso: qbft.sh vote <add|remove> <dirección>}"
    case "$action" in add) add=true ;; remove) add=false ;; *) echo "add o remove" >&2; exit 2 ;; esac
    for n in 1 2 3 4; do
      port=$((8545 + n))
      if out=$(rpc "$port" qbft_proposeValidatorVote "[\"$address\", $add]") && [ -n "$out" ]; then
        echo "  validator$n: $(echo "$out" | jq -c '.result // .error')"
      else
        echo "  validator$n: no responde (parado)"
      fi
    done
    echo "Comprueba en unos segundos: ./qbft.sh validators"
    ;;
  discard)
    # Un voto sigue pendiente aunque ya se haya aplicado: cada validador lo vuelve a meter en los
    # bloques que produce. Hay que retirarlo cuando el cambio es efectivo, para que un voto antiguo
    # no deshaga una decisión posterior.
    address="${2:?uso: qbft.sh discard <dirección>}"
    for n in 1 2 3 4; do
      out=$(rpc $((8545 + n)) qbft_discardValidatorVote "[\"$address\"]" || true)
      echo "  validator$n: $( [ -n "$out" ] && echo "$out" | jq -c '.result // .error' || echo 'no responde')"
    done
    ;;
  pending)
    for n in 1 2 3 4; do
      echo "validator$n: $(rpc $((8545 + n)) qbft_getPendingVotes | jq -c '.result // "no responde"' 2>/dev/null || echo 'no responde')"
    done
    ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
