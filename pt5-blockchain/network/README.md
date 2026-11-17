# Red privada EcoChain (Besu + QBFT)

Red EVM propia de PT5: 4 validadores con consenso QBFT y un nodo RPC, chainId `202611`, gas gratis,
solo nodos y cuentas autorizados. Cómo funciona por dentro: [../RED_PRIVADA.md](../RED_PRIVADA.md).
Guía de aprendizaje paso a paso (para entenderla y replicarla): [../GUIA_RED_PRIVADA.md](../GUIA_RED_PRIVADA.md).
Recorrido real del encendido al apagado, fichero a fichero y llamada a llamada: [../RECORRIDO_RED.md](../RECORRIDO_RED.md).

## Requisitos

- **Modo local:** Besu 26.10.2 (`besu` en el PATH o `BESU=/ruta/a/bin/besu`) y Java 21 o superior.
  Descarga: <https://github.com/besu-eth/besu/releases/tag/26.10.2> (comprobar el `.sha256`).
- **Modo Docker:** Docker con Compose. Imagen `hyperledger/besu:26.10.2`.
- `jq`, `curl` y `openssl`.

## Uso

```bash
./generate.sh                 # una vez: claves, genesis, permisos → data/ (secreto, no se versiona)

# Modo local (procesos en 127.0.0.1)
./local.sh start              # arranca los 5 nodos y espera bloques
./local.sh status             # bloque y peers de cada nodo
./local.sh stop               # para (la cadena se conserva en data/run-local/)
./local.sh reset              # borra la cadena (mantiene claves y genesis)

# Modo Docker (mismos puertos en el host)
HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d
docker compose ps
docker compose down
```

Desde `pt5-blockchain/` también: `npm run network:generate | network:start | network:status |
network:stop | network:reset | network:check`.

## Puertos (en el host, solo 127.0.0.1)

| Nodo | JSON-RPC | Métricas | P2P (solo modo local) |
|---|---|---|---|
| rpcnode | 8545 | 9549 | 30307 |
| validator1…4 | 8546…8549 | 9545…9548 | 30303…30306 |

La API, Hardhat y las herramientas usan **solo el nodo RPC (8545)**. Los puertos de los validadores
son para administrarlos (votar validadores).

## Conectar la API

La API (PT2) habla **solo con el nodo RPC**. Según dónde corra:

- **Mismo host, fuera de Docker:** `RPC_URL=http://127.0.0.1:8545`.
- **Contenedor en el mismo host** (el `api` de `pt2-dpp-api/backend/docker-compose.yml`): con la red
  en modo Docker, añadir [`api.compose.yml`](api.compose.yml), que lo une a la red
  `ecochain-network_ecochain` (nodo RPC = `http://rpcnode:8545`, ya en `--host-allowlist`), le pasa
  `data/api.env` y monta el gateway:

  ```bash
  docker compose -f pt2-dpp-api/backend/docker-compose.yml -f pt5-blockchain/network/api.compose.yml up --build
  ```

  `127.0.0.1:8545` **no** sirve desde dentro de un contenedor (es el propio contenedor); por eso
  `api.env` lleva las dos URL y el gateway usa la que responde.
- **Otra máquina:** no está abierto (el RPC solo escucha en 127.0.0.1 del host). Lo más sencillo es
  levantar la red en la misma VM que la API.

Prueba rápida desde donde corre la API:

```bash
curl -s -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}' "$RPC_URL"   # → "0x31773" (202611)
```

## Demos

```bash
# Tolerancia a fallos: con 3 de 4 validadores la red sigue; con 2 se para y se recupera sola
# (tras un parón QBFT dobla la espera de cada ronda: al volver los nodos puede tardar ~1 min)
./local.sh stop-node validator4      # (Docker: docker compose stop validator4)
./local.sh status
./local.sh start-node validator4

# Gobierno: quitar y volver a añadir un validador por votación (mayoría de validadores)
source data/network.env
./qbft.sh vote remove "$VALIDATOR4_ADDRESS" && sleep 10 && ./qbft.sh validators
./qbft.sh vote add "$VALIDATOR4_ADDRESS"    && sleep 10 && ./qbft.sh validators
./qbft.sh discard "$VALIDATOR4_ADDRESS"     # retirar el voto una vez aplicado
```

## Ficheros

| Fichero | Qué es |
|---|---|
| `qbftConfigFile.json` | Plantilla del genesis: chainId, forks, gas gratis, parámetros QBFT, nº de validadores |
| `generate.sh` | Genera `data/`: claves, cuentas (admin + las de `../config/entities.json`), genesis, permisos, static nodes, `network.env`. `--accounts` añade cuentas nuevas a una red ya generada |
| `besu-node.sh` | Arranca un nodo; es la configuración única que usan los dos modos |
| `local.sh` | Gestiona los 5 nodos como procesos locales |
| `docker-compose.yml` | Los 5 nodos en contenedores, con IPs fijas en 172.30.20.0/24 |
| `qbft.sh` | Lista validadores y gestiona votos |
| `data/` | Generado y **secreto** (claves privadas). Ignorado por Git |
