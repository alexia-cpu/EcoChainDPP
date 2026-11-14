#!/usr/bin/env bash
# Red EcoChain como procesos locales (sin Docker): 4 validadores + nodo RPC en 127.0.0.1.
#
#   ./local.sh start               arranca los 5 nodos y espera a que haya bloques
#   ./local.sh stop                para los 5 nodos (la cadena se conserva en data/run-local/)
#   ./local.sh status              estado de cada nodo, bloque actual y peers
#   ./local.sh logs <nodo>         sigue el log de un nodo
#   ./local.sh stop-node <nodo>    para un nodo (demo de tolerancia a fallos)
#   ./local.sh start-node <nodo>   lo vuelve a arrancar
#   ./local.sh reset               para todo y borra la cadena (mantiene claves y genesis)
#
# Besu: $BESU, o `besu` del PATH. Necesita Java 21 o superior.
set -euo pipefail
cd "$(dirname "$0")"

NODES=(validator1 validator2 validator3 validator4 rpcnode)
RUN=data/run-local
export BESU="${BESU:-besu}"

rpc_port() { case "$1" in rpcnode) echo 8545 ;; validator*) echo $((8545 + ${1#validator})) ;; esac; }
pid_of() { [ -f "$RUN/$1.pid" ] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null && cat "$RUN/$1.pid"; }
rpc() {  # rpc <puerto> <método> [params-json]
  curl -s -m 2 -H 'Content-Type: application/json' \
    -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$1"
}

start_node() {
  if pid_of "$1" >/dev/null; then echo "  $1 ya está en marcha"; return; fi
  mkdir -p "$RUN"
  nohup ./besu-node.sh "$1" local > "$RUN/$1.log" 2>&1 &
  echo $! > "$RUN/$1.pid"
  echo "  $1 arrancado (pid $!, RPC 127.0.0.1:$(rpc_port "$1"))"
}

stop_node() {
  local pid
  if pid=$(pid_of "$1"); then
    kill "$pid"
    for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    echo "  $1 parado"
  fi
  rm -f "$RUN/$1.pid"
}

status() {
  printf '%-11s %-8s %-8s %-6s\n' NODO ESTADO BLOQUE PEERS
  for node in "${NODES[@]}"; do
    local port block peers state=parado
    port=$(rpc_port "$node")
    if pid_of "$node" >/dev/null; then
      state=activo
      # || true: un nodo recién arrancado aún no tiene el RPC abierto y curl falla; sin esto,
      # set -e cortaría la tabla a medias
      block=$(rpc "$port" eth_blockNumber | jq -r '.result // empty' 2>/dev/null || true)
      peers=$(rpc "$port" net_peerCount | jq -r '.result // empty' 2>/dev/null || true)
      [ -n "$block" ] && block=$((block)) || block="-"
      [ -n "$peers" ] && peers=$((peers)) || peers="-"
    fi
    printf '%-11s %-8s %-8s %-6s\n' "$node" "$state" "${block:--}" "${peers:--}"
  done
}

# Espera a que se produzca un bloque NUEVO. No basta con que el nodo RPC conteste: al reanudar una
# cadena guardada responde enseguida con el último bloque en disco, antes de que los validadores
# hayan vuelto a llegar al quórum.
wait_for_blocks() {
  printf 'Esperando bloques'
  local first=""
  for _ in $(seq 1 90); do
    local b
    b=$(rpc 8545 eth_blockNumber | jq -r '.result // empty' 2>/dev/null || true)
    if [ -n "$b" ]; then
      if [ -z "$first" ]; then first=$((b))
      elif [ $((b)) -gt "$first" ]; then echo " ok (bloque $((b)))"; return; fi
    fi
    printf '.'; sleep 1
  done
  echo; echo "La red no produce bloques. Mira: ./local.sh logs validator1" >&2; exit 1
}

case "${1:-}" in
  start)
    [ -f data/genesis.json ] || { echo "Falta network/data/: ejecuta ./generate.sh" >&2; exit 1; }
    for node in "${NODES[@]}"; do start_node "$node"; done
    wait_for_blocks
    status
    ;;
  stop) for node in "${NODES[@]}"; do stop_node "$node"; done ;;
  status) status ;;
  logs) tail -f "$RUN/${2:?uso: local.sh logs <nodo>}.log" ;;
  stop-node) stop_node "${2:?uso: local.sh stop-node <nodo>}" ;;
  start-node) start_node "${2:?uso: local.sh start-node <nodo>}" ;;
  reset)
    for node in "${NODES[@]}"; do stop_node "$node"; done
    rm -rf "$RUN"
    echo "Cadena borrada. Las claves y el genesis siguen en network/data/."
    ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
