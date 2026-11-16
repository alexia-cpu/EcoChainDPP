#!/usr/bin/env bash
# La blockchain de EcoChain en un solo comando (para PT2 y cualquiera que quiera probar la API):
#
#   ./ecochain.sh up       genera la red (la primera vez), la arranca, despliega el contrato si hace
#                          falta y deja network/data/api.env, que el gateway de la API lee solo
#   ./ecochain.sh up --docker | --local   cambia de modo (para la red del otro modo antes)
#   ./ecochain.sh status   estado de los nodos y del contrato
#   ./ecochain.sh down     para la red (la cadena se conserva para el próximo up)
#   ./ecochain.sh reset    para la red y borra la cadena (mantiene las claves); el próximo up redespliega
#
# Demo y operación (con la red levantada):
#   ./ecochain.sh demo                     ciudadanos con ECO, productos con historial y reciclajes
#   ./ecochain.sh reward 0x<wallet> [n]    da n ECO (25 por defecto) a una wallet, p. ej. la de un
#                                          usuario de la app (walletAddress de GET /v1/users/me)
#   ./ecochain.sh check                    validadores, ritmo de bloques, peers y permisos de cuenta
#   ./ecochain.sh stop-node validator4     tolerancia a fallos (start-node lo vuelve a arrancar)
#   ./ecochain.sh logs [nodo]              logs de los nodos
#
# Se puede repetir `up` siempre: lo que ya está hecho se salta.
# Modo: contenedores si hay `docker compose`, `podman compose` o `podman-compose`; si no, Besu local
# ($BESU o `besu` en el PATH, Java 21+).
# Se recuerda el modo con el que se arrancó. El despliegue usa Node 22+ del host si lo hay, y si no un
# contenedor node:22 (ECOCHAIN_DEPLOY=container lo fuerza, para probar lo que verá quien no tiene Node).
set -euo pipefail
cd "$(dirname "$0")"

RPC=http://127.0.0.1:8545
DATA=network/data
DEPLOYMENT=deployments/ecochain.json

say() { printf '\033[1m== %s\033[0m\n' "$*"; }
die() { printf '\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

for tool in curl jq openssl; do
  command -v "$tool" >/dev/null 2>&1 || die "falta '$tool' (apt install $tool / dnf install $tool)"
done

# Motor de contenedores: Docker o Podman (las VMs usan Podman). ECOCHAIN_COMPOSE lo fuerza,
# p. ej. ECOCHAIN_COMPOSE=podman-compose
COMPOSE=()
if [ -n "${ECOCHAIN_COMPOSE:-}" ]; then read -ra COMPOSE <<< "$ECOCHAIN_COMPOSE"
elif docker compose version >/dev/null 2>&1; then COMPOSE=(docker compose)
elif podman compose version >/dev/null 2>&1; then COMPOSE=(podman compose)
elif command -v podman-compose >/dev/null 2>&1; then COMPOSE=(podman-compose)
fi
# Los nodos corren con tu usuario (tienen que leer y escribir network/data). Con Podman, además
# network/podman.compose.yml (keep-id: tu uid es el mismo dentro y fuera del contenedor).
export HOST_UID HOST_GID
HOST_UID=$(id -u)
HOST_GID=$(id -g)
PODMAN=0
if [[ "${COMPOSE[*]}" == *podman* ]] || docker --version 2>/dev/null | grep -qi podman; then PODMAN=1; fi
rpc() {  # rpc <método> [params-json] → result (vacío si no responde)
  curl -s -m 3 -H 'Content-Type: application/json' \
    -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":${2:-[]}}" "$RPC" 2>/dev/null |
    jq -r '.result // empty' 2>/dev/null || true
}
compose() {
  [ ${#COMPOSE[@]} -gt 0 ] || die "no encuentro docker compose, podman compose ni podman-compose"
  local files=(-f network/docker-compose.yml)
  [ "$PODMAN" = 1 ] && files+=(-f network/podman.compose.yml)
  "${COMPOSE[@]}" "${files[@]}" "$@"
}

mode() {
  if [ -n "${ECOCHAIN_MODE:-}" ]; then echo "$ECOCHAIN_MODE"
  elif [ -f "$DATA/.mode" ]; then cat "$DATA/.mode"            # el mismo modo con el que se arrancó
  elif [ ${#COMPOSE[@]} -gt 0 ]; then echo docker               # "docker" = contenedores (Docker o Podman)
  elif [ -n "${BESU:-}" ] || command -v besu >/dev/null 2>&1; then echo local
  else die "hace falta Docker/Podman con compose (recomendado) o Besu 26.10.2 + Java 21. Ver network/README.md"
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
  if [ "${ECOCHAIN_DEPLOY:-}" != container ] && command -v node >/dev/null 2>&1 &&
     [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 22 ]; then
    [ -f node_modules/.package-lock.json ] || npm ci --no-audit --no-fund
    API_RPC_URL="$api_rpc" npx hardhat run "$1" --network ecochain
  elif [ "$(mode)" = docker ]; then
    mkdir -p node_modules   # punto de montaje del volumen: si lo crea Docker, sería de root en tu carpeta
    API_RPC_URL="$api_rpc" SCRIPT="$1" compose --profile deploy run --rm deploy
  else
    die "hace falta Node 22+ (nvm install 22) para desplegar en modo local"
  fi
}

up() {
  case "${1:-}" in
    --docker|--local)
      local wanted=${1#--}
      if [ -f "$DATA/.mode" ] && [ "$(cat "$DATA/.mode")" != "$wanted" ]; then
        say "Cambiando de modo $(cat "$DATA/.mode") → $wanted: parando la red anterior"
        down
      fi
      export ECOCHAIN_MODE=$wanted ;;
    "") ;;
    *) die "opción desconocida: $1 (usa --docker o --local)" ;;
  esac
  local m; m=$(mode)
  if [ ! -f "$DATA/genesis.json" ]; then
    say "Generando la red (claves, genesis y permisos en $DATA/, secreto)"
    network/generate.sh
  else
    # Cuentas nuevas de config/entities.json: si cambia la allowlist, hay que reiniciar los nodos
    local before; before=$(cat "$DATA"/permissions-*.toml | cksum)
    network/generate.sh --accounts >/dev/null
    if [ "$before" != "$(cat "$DATA"/permissions-*.toml | cksum)" ] && [ -n "$(rpc eth_blockNumber)" ]; then
      say "Cuentas nuevas: reiniciando los nodos para aplicar la allowlist"
      down
    fi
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

need_contract() { deployed || die "no hay contrato en esta cadena: ./ecochain.sh up"; }

# Scripts de Hardhat sobre la red ya levantada (con Node del host o en el contenedor de despliegue)
run_script() {
  local api_rpc="$RPC"
  [ "$(mode)" = docker ] && api_rpc="$RPC,http://rpcnode:8545"
  hardhat "$api_rpc" "$1"
}

node_ctl() {  # node_ctl stop|start <nodo>
  [[ "${2:-}" =~ ^(validator[1-4]|rpcnode)$ ]] || die "uso: ./ecochain.sh $1-node validator1..4|rpcnode"
  if [ "$(mode)" = docker ]; then compose "$1" "$2"; else network/local.sh "$1-node" "$2"; fi
}

case "${1:-}" in
  up) up "${2:-}" ;;
  status) status ;;
  down) down ;;
  reset) reset ;;
  check) run_script scripts/check-network.js ;;
  demo) need_contract; run_script scripts/demo.js ;;
  reward)
    need_contract
    [[ "${2:-}" =~ ^0x[0-9a-fA-F]{40}$ ]] || die "uso: ./ecochain.sh reward 0x<dirección> [cantidad]"
    [[ "${3:-25}" =~ ^[1-9][0-9]*$ ]] || die "la cantidad tiene que ser un entero > 0"
    export REWARD_TO="$2" REWARD_AMOUNT="${3:-25}"
    run_script scripts/demo.js ;;
  logs) if [ "$(mode)" = docker ]; then compose logs -f --tail=50 "${@:2}"; else tail -f network/data/run-local/*.log; fi ;;
  stop-node|start-node) node_ctl "${1%-node}" "${2:-}" ;;
  *) sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
