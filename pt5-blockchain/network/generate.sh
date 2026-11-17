#!/usr/bin/env bash
# Genera la red privada EcoChain (Besu + QBFT) en network/data/:
#   - claves de los 4 validadores y del nodo RPC (identidad P2P de cada nodo)
#   - cuentas Ethereum: "admin" (despliega y administra) y una de transacciones por empresa de
#     ../config/entities.json ("platform" = la API, y las entidades de la demo)
#   - genesis.json con los 4 validadores en extraData y saldo inicial para admin y platform
#   - listas de permisos (nodos y cuentas) para el modo local y para Docker
#   - network.env con las direcciones y enodes, para los demás scripts
#
#   ./generate.sh           genera la red (falla si ya existe: no pisa claves)
#   ./generate.sh --force   borra network/data/ (claves y cadena) y la genera de nuevo
#   ./generate.sh --accounts  red ya generada: crea las cuentas que falten de config/entities.json y
#                             las añade a la allowlist de cada nodo (sin tocar la cadena; reinicia los nodos)
#
# Besu: usa $BESU si está definido, si no `besu` del PATH, y si no la imagen Docker $BESU_IMAGE.
# Todo lo que se genera es secreto (claves privadas): network/data/ no se versiona.
set -euo pipefail
cd "$(dirname "$0")"

BESU_IMAGE="${BESU_IMAGE:-docker.io/hyperledger/besu:26.10.2}"
DATA=data
CHAIN_ID=$(jq -r '.genesis.config.chainId' qbftConfigFile.json)
# Saldo inicial de admin y platform: 10^24 wei = 1.000.000 ETH de la red privada. Con gas a precio 0
# no hace falta, pero evita fallos si alguna herramienta calcula comisiones distintas de 0.
INITIAL_BALANCE=0xd3c21bcecceda1000000

besu() {
  if [ -n "${BESU:-}" ]; then "$BESU" "$@"
  elif type -P besu >/dev/null; then command besu "$@"   # type -P: solo el PATH (command -v vería esta función)
  elif command -v docker >/dev/null && ! docker --version 2>/dev/null | grep -qi podman; then
    docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/network" -w /network "$BESU_IMAGE" "$@"
  elif command -v podman >/dev/null; then   # Podman sin root: keep-id = tu mismo uid dentro
    podman run --rm --userns=keep-id -u "$(id -u):$(id -g)" -v "$PWD:/network" -w /network "$BESU_IMAGE" "$@"
  else
    echo "Hace falta Besu, Docker o Podman para generar la red" >&2; exit 1
  fi
}

# Clave privada secp256k1 aleatoria en el formato de Besu (0x + 64 hex). Un valor >= n (orden de la
# curva) tiene probabilidad ~2^-128: en la práctica nunca ocurre, y Besu lo rechazaría al leerlo.
new_key() { printf '0x%s' "$(openssl rand -hex 32)" > "$1"; chmod 600 "$1"; }

# Cuentas que pueden enviar transacciones: admin + una por empresa (platform incluida)
ENTITIES=../config/entities.json
# + spareAccounts cuentas de reserva (entity01...) para las entidades que se den de alta desde la API
mapfile -t ACCOUNTS < <(echo admin; jq -r '.entities[].account' "$ENTITIES";
  for i in $(seq 1 "$(jq -r '.spareAccounts // 0' "$ENTITIES")"); do printf 'entity%02d\n' "$i"; done)

make_account() {  # crea la cuenta si no existe (no pisa claves)
  local key="$DATA/accounts/$1.key"
  [ -f "$key" ] && return 0
  new_key "$key"
  besu public-key export-address --node-private-key-file="$key" --to="$DATA/accounts/$1.address" >/dev/null 2>&1
  echo "  $1: $(cat "$DATA/accounts/$1.address")"
}
accounts_allowlist() {
  local list="" name
  for name in "${ACCOUNTS[@]}"; do list+="\"$(cat "$DATA/accounts/$name.address")\","; done
  echo "accounts-allowlist=[${list%,}]"
}

if [ "${1:-}" = "--accounts" ]; then
  [ -f "$DATA/genesis.json" ] || { echo "No existe network/data/: ejecuta ./generate.sh" >&2; exit 1; }
  echo "== Cuentas"
  mkdir -p "$DATA/accounts"
  for name in "${ACCOUNTS[@]}"; do make_account "$name"; done
  # Plantillas y copia de cada nodo (besu-node.sh solo copia la plantilla si el nodo no tiene una)
  line=$(accounts_allowlist)
  for file in "$DATA"/permissions-*.toml "$DATA"/run-*/*/permissions.toml; do
    [ -f "$file" ] || continue
    sed -i '/^accounts-allowlist=/d' "$file"
    echo "$line" >> "$file"
  done
  echo "Allowlist con ${#ACCOUNTS[@]} cuentas. Reinicia los nodos para aplicarla:"
  echo "  ./local.sh stop && ./local.sh start     o   docker compose restart"
  exit 0
fi

if [ -e "$DATA" ]; then
  if [ "${1:-}" != "--force" ]; then
    echo "network/data/ ya existe. Usa --force para regenerar la red (se pierden claves y cadena)." >&2
    exit 1
  fi
  rm -rf "$DATA"
fi
mkdir -p "$DATA/accounts"

echo "== Cuentas"
for name in "${ACCOUNTS[@]}"; do make_account "$name"; done
ADMIN=$(cat "$DATA/accounts/admin.address")
PLATFORM=$(cat "$DATA/accounts/platform.address")

echo "== Genesis y claves de los validadores"
jq --arg a "${ADMIN#0x}" --arg p "${PLATFORM#0x}" --arg b "$INITIAL_BALANCE" \
  '.genesis.alloc = {($a): {balance: $b}, ($p): {balance: $b}}' \
  qbftConfigFile.json > "$DATA/qbftConfigFile.json"
besu operator generate-blockchain-config --config-file="$DATA/qbftConfigFile.json" \
  --to="$DATA/networkFiles" --private-key-file-name=key.priv >/dev/null 2>&1
mv "$DATA/networkFiles/genesis.json" "$DATA/genesis.json"

# Besu deja cada validador en networkFiles/keys/<dirección>/. Se renombran a validator1..4
# (orden alfabético de la dirección: estable para una misma generación).
i=0
for dir in $(find "$DATA/networkFiles/keys" -mindepth 1 -maxdepth 1 -type d | sort); do
  i=$((i + 1))
  mkdir -p "$DATA/validator$i"
  mv "$dir/key.priv" "$DATA/validator$i/key"
  mv "$dir/key.pub" "$DATA/validator$i/key.pub"
  chmod 600 "$DATA/validator$i/key"
  basename "$dir" > "$DATA/validator$i/address"
  echo "  validator$i: $(cat "$DATA/validator$i/address")"
done
rm -rf "$DATA/networkFiles" "$DATA/qbftConfigFile.json"

echo "== Nodo RPC (no validador)"
mkdir -p "$DATA/rpcnode"
new_key "$DATA/rpcnode/key"
besu public-key export --node-private-key-file="$DATA/rpcnode/key" --to="$DATA/rpcnode/key.pub" >/dev/null 2>&1
echo "  rpcnode: identidad P2P generada"

# enode://<clave pública sin 0x>@<host>:<puerto>: identidad + dirección de red de cada nodo.
# Puertos P2P en modo local (todos en 127.0.0.1) y direcciones fijas en la red de Docker
# (las mismas que besu-node.sh y docker-compose.yml).
NODES=(validator1 validator2 validator3 validator4 rpcnode)
enode() { echo "enode://$(sed 's/^0x//' "$DATA/$1/key.pub")@$2:$3"; }
enode_list() {  # $1 = local | docker → "enode1","enode2",...
  local list="" idx=0
  for node in "${NODES[@]}"; do
    if [ "$1" = local ]; then list+="\"$(enode "$node" 127.0.0.1 $((30303 + idx)))\","
    else list+="\"$(enode "$node" "172.30.20.$((11 + idx))" 30303)\","; fi
    idx=$((idx + 1))
  done
  echo "${list%,}"
}
for mode in local docker; do
  cat > "$DATA/permissions-$mode.toml" <<EOF
# Generado por generate.sh. Besu lo reescribe si se cambian las listas por API (perm_*).
# Nodos que pueden conectarse a la red (enode) y cuentas que pueden enviar transacciones.
nodes-allowlist=[$(enode_list "$mode")]
$(accounts_allowlist)
EOF
  # Static nodes: cada nodo se conecta a todos los demás (malla completa), sin depender del
  # descubrimiento. Es lo normal en una red con permisos, donde los nodos se conocen de antemano.
  echo "[$(enode_list "$mode")]" | jq . > "$DATA/static-nodes-$mode.json"
done

cat > "$DATA/network.env" <<EOF
# Generado por generate.sh
CHAIN_ID=$CHAIN_ID
ADMIN_ADDRESS=$ADMIN
PLATFORM_ADDRESS=$PLATFORM
VALIDATOR1_ADDRESS=$(cat "$DATA/validator1/address")
VALIDATOR2_ADDRESS=$(cat "$DATA/validator2/address")
VALIDATOR3_ADDRESS=$(cat "$DATA/validator3/address")
VALIDATOR4_ADDRESS=$(cat "$DATA/validator4/address")
BOOTNODE_LOCAL=$(enode validator1 127.0.0.1 30303)
BOOTNODE_DOCKER=$(enode validator1 172.30.20.11 30303)
EOF

echo
echo "Red generada en network/data/ (chainId $CHAIN_ID). Siguiente paso:"
echo "  ./local.sh start          (procesos locales)   o   docker compose up -d   (Docker)"
