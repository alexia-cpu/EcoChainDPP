#!/usr/bin/env bash
# La blockchain de EcoChain en un solo comando (para PT2 y cualquiera que quiera probar la API):
#
#   ./ecochain.sh up       genera la red (la primera vez), la arranca, despliega el contrato si hace
#                          falta y deja network/data/api.env, que el gateway de la API lee solo
#   ./ecochain.sh status   estado de los nodos y del contrato
#   ./ecochain.sh down     para la red (la cadena se conserva para el próximo up)
#   ./ecochain.sh reset    para la red y borra la cadena (mantiene las claves); el próximo up redespliega
#
# Se puede repetir `up` siempre: lo que ya está hecho se salta.
# Modo: Docker si `docker compose` está disponible; si no, Besu local ($BESU o `besu` en el PATH, Java 21+).
# ECOCHAIN_MODE=docker|local lo fuerza. El despliegue usa Node del host si lo hay, y si no un contenedor.
set -euo pipefail
cd "$(dirname "$0")"

RPC=http://127.0.0.1:8545
DATA=network/data
DEPLOYMENT=deployments/ecochain.json
export HOST_UID HOST_GID
HOST_UID=$(id -u)
HOST_GID=$(id -g)

say() { printf '\033[1m== %s\033[0m\n' "$*"; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }
rpc() {  # rpc <método> [params-json] → result (vacío si no responde)
  curl -s -m 3 -H 'Content-Type: application/json' \
    -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":${2:-[]}}" "$RPC" 2>/dev/null |
    jq -r '.result // empty' 2>/dev/null || true
}
compose() { docker compose -f network/docker-compose.yml "$@"; }

mode() {
  if [ -n "${ECOCHAIN_MODE:-}" ]; then echo "$ECOCHAIN_MODE"
  elif [ -f "$DATA/.mode" ]; then cat "$DATA/.mode"            # el mismo modo con el que se arrancó
  elif docker compose version >/dev/null 2>&1; then echo docker
  elif [ -n "${BESU:-}" ] || command -v besu >/dev/null 2>&1; then echo local
  else die "hace falta Docker (recomendado) o Besu 26.10.2 + Java 21. Ver network/README.md"
  fi
}

wait_blocks() {
  for _ in $(seq 1 60); do
    local block; block=$(rpc eth_blockNumber)
    if [ -n "$block" ] && [ $((block)) -gt 0 ]; then echo "  red produciendo bloques (bloque $((block)))"; return; fi
    sleep 2
  done
  die "la red no produce bloques en $RPC. Mira: ./ecochain.sh status"
}

deployed() {  # el contrato de deployments/ecochain.json existe en esta cadena
  [ -f "$DEPLOYMENT" ] || return 1
  local code; code=$(rpc eth_getCode "[\"$(jq -r .address "$DEPLOYMENT")\",\"latest\"]")
  [ -n "$code" ] && [ "$code" != "0x" ]
}

hardhat() {  # hardhat <script>: con Node del host (22+) o, si no hay, en un contenedor node:22
  local api_rpc="$1"; shift
  if command -v node >/dev/null 2>&1 && [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 22 ]; then
    [ -d node_modules ] || npm ci --no-audit --no-fund
    API_RPC_URL="$api_rpc" npx hardhat run "$1" --network ecochain
  elif [ "$(mode)" = docker ]; then
    API_RPC_URL="$api_rpc" SCRIPT="$1" compose run --rm deploy
  else
    die "hace falta Node 22+ (nvm install 22) para desplegar en modo local"
  fi
}

up() {
  local m; m=$(mode)
  if [ ! -f "$DATA/genesis.json" ]; then
    say "Generando la red (claves, genesis y permisos en $DATA/, secreto)"
    network/generate.sh
  else
    network/generate.sh --accounts >/dev/null   # cuentas nuevas de config/entities.json, si las hay
  fi
  echo "$m" > "$DATA/.mode"

  say "Arrancando la red ($m)"
  if [ "$m" = docker ]; then compose up -d; else network/local.sh start; fi
  wait_blocks

  # En Docker, la API puede estar en el host (127.0.0.1) o en un contenedor de la red (rpcnode)
  local api_rpc="$RPC"
  [ "$m" = docker ] && api_rpc="$RPC,http://rpcnode:8545"
  if deployed; then
    say "Contrato ya desplegado: comprobando empresas y emisores"
    hardhat "$api_rpc" scripts/entities.js
  else
    say "Desplegando EcoChainRegistry"
    hardhat "$api_rpc" scripts/deploy.js
  fi
  deployed || die "el despliegue no ha dejado contrato en la red"

  echo
  say "Blockchain lista"
  echo "  chainId   $(( $(rpc eth_chainId) ))"
  echo "  contrato  $(jq -r .address "$DEPLOYMENT")"
  echo "  RPC       $RPC$([ "$m" = docker ] && echo "  (desde un contenedor: http://rpcnode:8545)")"
  echo "  API       $DATA/api.env (get_gateway() lo lee solo; secreto, no se versiona)"
}

status() {
  local m; m=$(mode)
  if [ "$m" = docker ]; then compose ps; else network/local.sh status; fi
  if deployed; then echo "Contrato: $(jq -r .address "$DEPLOYMENT") (desplegado)"
  else echo "Contrato: no desplegado en esta cadena (./ecochain.sh up)"; fi
}

down() {
  if [ "$(mode)" = docker ]; then compose down; else network/local.sh stop; fi
}

reset() {
  local m; m=$(mode)
  down
  rm -rf "$DATA/run-$m" "$DEPLOYMENT" "$DATA/api.env"
  echo "Cadena borrada (claves conservadas). ./ecochain.sh up la vuelve a crear y redespliega."
}

case "${1:-}" in
  up) up ;;
  status) status ;;
  down) down ;;
  reset) reset ;;
  *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
