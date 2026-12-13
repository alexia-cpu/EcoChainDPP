#!/usr/bin/env bash
# Arranca UN nodo Besu de la red EcoChain. Lo usan los dos modos, así la configuración es una sola:
#   ./besu-node.sh <nodo> local    procesos en esta máquina (lo lanza local.sh)
#   ./besu-node.sh <nodo> docker   dentro de un contenedor (entrypoint de docker-compose.yml)
# <nodo>: validator1 | validator2 | validator3 | validator4 | rpcnode
#
# Puertos:                 local (127.0.0.1)          docker (dentro de cada contenedor)
#   P2P                    30303 + i (i = 0..4)       30303
#   JSON-RPC HTTP          rpcnode 8545,              8545 (docker-compose publica en el host
#                          validatorN 8545 + N        los mismos números que el modo local)
#   Métricas Prometheus    9545 + i                   9545
set -euo pipefail
cd "$(dirname "$0")"

NODE="${1:?uso: besu-node.sh <validator1..4|rpcnode> <local|docker>}"
MODE="${2:?uso: besu-node.sh <nodo> <local|docker>}"
DATA=data
BESU="${BESU:-besu}"

case "$NODE" in
  validator1) IDX=0 ;; validator2) IDX=1 ;; validator3) IDX=2 ;; validator4) IDX=3 ;; rpcnode) IDX=4 ;;
  *) echo "nodo desconocido: $NODE" >&2; exit 2 ;;
esac
[ -f "$DATA/genesis.json" ] || { echo "Falta network/data/: ejecuta ./generate.sh" >&2; exit 1; }
# shellcheck source=/dev/null
source "$DATA/network.env"

RUN="$DATA/run-$MODE/$NODE"   # separado por modo: cada uno tiene sus propios enodes
mkdir -p "$RUN"
# Cada nodo trabaja con su propia copia de los permisos: Besu reescribe el fichero si se modifican
# las listas por API, y varios procesos escribiendo el mismo fichero se pisarían.
[ -f "$RUN/permissions.toml" ] || cp "$DATA/permissions-$MODE.toml" "$RUN/permissions.toml"

if [ "$MODE" = local ]; then
  P2P_HOST=127.0.0.1; P2P_PORT=$((30303 + IDX)); BOOTNODE="$BOOTNODE_LOCAL"
  RPC_HOST=127.0.0.1; METRICS_PORT=$((9545 + IDX))
  if [ "$NODE" = rpcnode ]; then RPC_PORT=8545; else RPC_PORT=$((8546 + IDX)); fi
else
  P2P_HOST="172.30.20.$((11 + IDX))"; P2P_PORT=30303; BOOTNODE="$BOOTNODE_DOCKER"
  RPC_HOST=0.0.0.0; RPC_PORT=8545; METRICS_PORT=9545
fi

# APIs JSON-RPC. El nodo RPC es la puerta de la API (PT2) y de las herramientas: lectura, envío de
# transacciones y consulta de validadores. Los validadores además exponen ADMIN y PERM (gestión de
# peers y permisos) y QBFT para votar validadores; en Docker solo se publican en 127.0.0.1 del host.
if [ "$NODE" = rpcnode ]; then APIS=ETH,NET,WEB3,QBFT,TXPOOL
else APIS=ETH,NET,WEB3,QBFT,ADMIN,PERM,TXPOOL; fi

ARGS=(
  --genesis-file="$DATA/genesis.json"
  --node-private-key-file="$DATA/$NODE/key"
  --data-path="$RUN/db"
  --sync-mode=FULL                       # red nueva desde el genesis: se ejecutan todos los bloques
  --p2p-host="$P2P_HOST" --p2p-port="$P2P_PORT"
  --static-nodes-file="$DATA/static-nodes-$MODE.json"   # malla completa entre los 5 nodos
  --discovery-mode=V4                    # descubrimiento clásico por enode (el de los bootnodes)
  --min-gas-price=0                      # gas gratis (con zeroBaseFee del genesis)
  --permissions-nodes-config-file-enabled --permissions-nodes-config-file="$RUN/permissions.toml"
  --permissions-accounts-config-file-enabled --permissions-accounts-config-file="$RUN/permissions.toml"
  --rpc-http-enabled --rpc-http-host="$RPC_HOST" --rpc-http-port="$RPC_PORT" --rpc-http-api="$APIS"
  --host-allowlist=localhost,127.0.0.1,"$NODE",172.16.4.60
  --rpc-max-logs-range=0                 # sin límite en eth_getLogs (por defecto 5000 bloques): el
                                         # gateway busca la tx original de un anclaje/reciclaje desde el bloque 0
  --metrics-enabled --metrics-host="$RPC_HOST" --metrics-port="$METRICS_PORT"
)
# validator1 es el bootnode: los demás lo usan para descubrir la red
[ "$NODE" = validator1 ] || ARGS+=(--bootnodes="$BOOTNODE")

exec "$BESU" "${ARGS[@]}"
