# Recorrido completo de la red EcoChain: del encendido al apagado

> **Qué es este documento.** Una traza **real**, paso a paso, de todo lo que ocurre desde que
> enciendes la red hasta que la apagas. En medio, los clientes se conectan y hacen sus llamadas: la
> comprobación, el despliegue, la demo y la API. Para cada paso se indica qué fichero se ejecuta,
> qué ficheros lee o escribe, las líneas que importan y lo que hacen.
>
> **De dónde salen los datos.** Ejecución del 14/11/2026 sobre una copia de tu red (las mismas
> claves y la misma cadena), con Besu 26.10.2:
> - Los **logs** son los de los propios nodos.
> - Las **llamadas JSON-RPC** se capturaron con un proxy ([tools/rpc-proxy.js](tools/rpc-proxy.js))
>   puesto entre los clientes y el nodo RPC.
> - Las **transacciones** se descodificaron byte a byte.
> - Todas las horas son locales (UTC+1).
>
> Los números de bloque, direcciones y hashes son los de esa ejecución. En tu máquina cambian, pero
> la secuencia es la misma.
>
> Documentos relacionados: [GUIA_RED_PRIVADA.md](GUIA_RED_PRIVADA.md) (conceptos, para qué sirve cada
> pieza, cómo replicarla) y [RED_PRIVADA.md](RED_PRIVADA.md) (reporte de lo construido).

---

## Índice

- [Mapa del recorrido](#mapa-del-recorrido)
- [Fase 0 · Generación de la red (una sola vez, antes de todo)](#fase-0--generación-de-la-red-una-sola-vez-antes-de-todo)
- [Fase 1 · `npm run network:start`: del comando a 5 procesos](#fase-1--npm-run-networkstart-del-comando-a-5-procesos)
- [Fase 2 · `besu-node.sh`: de nombre de nodo a línea de comandos](#fase-2--besu-nodesh-de-nombre-de-nodo-a-línea-de-comandos)
- [Fase 3 · Dentro de Besu: el arranque de un nodo](#fase-3--dentro-de-besu-el-arranque-de-un-nodo)
- [Fase 4 · Los nodos se encuentran y se ponen al día](#fase-4--los-nodos-se-encuentran-y-se-ponen-al-día)
- [Fase 5 · El consenso arranca: primer bloque nuevo](#fase-5--el-consenso-arranca-primer-bloque-nuevo)
- [Fase 6 · `local.sh` confirma que la red está viva](#fase-6--localsh-confirma-que-la-red-está-viva)
- [Fase 7 · Primer cliente: `network:check`](#fase-7--primer-cliente-networkcheck)
- [Fase 8 · Despliegue del contrato: `deploy:ecochain`](#fase-8--despliegue-del-contrato-deployecochain)
- [Fase 9 · Llamadas al contrato: `interact:ecochain`](#fase-9--llamadas-al-contrato-interactecochain)
- [Fase 10 · La API se conecta y registra un reciclaje (web3.py)](#fase-10--la-api-se-conecta-y-registra-un-reciclaje-web3py)
- [Fase 11 · `npm run network:stop`: el apagado](#fase-11--npm-run-networkstop-el-apagado)
- [Fase 12 · Qué cambia en modo Docker](#fase-12--qué-cambia-en-modo-docker)
- [Anexo A · Todos los ficheros: quién los lee y quién los escribe](#anexo-a--todos-los-ficheros-quién-los-lee-y-quién-los-escribe)
- [Anexo B · Cómo repetir esta traza tú mismo](#anexo-b--cómo-repetir-esta-traza-tú-mismo)
- [Anexo C · Fallos encontrados al hacer esta traza](#anexo-c--fallos-encontrados-al-hacer-esta-traza)

---

## Mapa del recorrido

```mermaid
flowchart TB
  F0["Fase 0 · generate.sh (una vez)<br/>claves, genesis, permisos → data/"]
  F1["Fase 1 · npm run network:start<br/>package.json → local.sh start"]
  F2["Fase 2 · besu-node.sh × 5<br/>nombre de nodo → parámetros → exec besu"]
  F3["Fase 3 · arranque interno de Besu<br/>JVM, genesis, clave, base de datos, puertos"]
  F4["Fase 4 · P2P<br/>static nodes, bootnode, allowlist, sincronización"]
  F5["Fase 5 · QBFT<br/>primer bloque nuevo (ronda 1)"]
  F6["Fase 6 · local.sh: wait_for_blocks + status"]
  F7["Fase 7 · check-network.js<br/>15 llamadas JSON-RPC"]
  F8["Fase 8 · deploy.js<br/>creación del contrato + setIssuer"]
  F9["Fase 9 · interact.js<br/>anchorDppSigned + recordRecycling"]
  F10["Fase 10 · API (web3.py)<br/>conexión, lecturas, recordRecycling, error"]
  F11["Fase 11 · npm run network:stop<br/>SIGTERM, cierre ordenado, la cadena queda en disco"]
  F0 --> F1 --> F2 --> F3 --> F4 --> F5 --> F6 --> F7 --> F8 --> F9 --> F10 --> F11
```

Cronología real de la ejecución:

| Hora | Qué pasa | Bloque |
|---|---|---|
| 12:07:13 | `local.sh start` lanza los 5 nodos | 248 (en disco) |
| 12:07:14 | Besu empieza a arrancar en los 5 procesos | |
| 12:07:23 | Los validadores abren RPC y P2P | |
| 12:07:26 | El nodo RPC abre RPC y P2P | |
| 12:07:29 | **Primer bloque nuevo** (#249, ronda 1, propuesto por validator2) | 249 |
| 12:07:35 | `local.sh` ve el bloque nuevo y muestra la tabla (21,6 s en total) | 252 |
| 12:08:01 | `network:check` (6 s) | 265 |
| 12:08:26 | `deploy:ecochain`: contrato en el bloque 278, `setIssuer` en el 279 | 278-279 |
| 12:08:31 | `interact:ecochain`: anclaje en el 281, reciclaje en el 282 | 281-282 |
| 12:09:51 | La API (web3.py): reciclaje en el bloque 321 | 321 |
| 12:10:22 | `local.sh stop` (12,8 s): validator1 se para | 335 (último) |
| 12:10:34 | El último nodo (rpcnode) termina | |

---

## Fase 0 · Generación de la red (una sola vez, antes de todo)

**Comando:** `npm run network:generate` → `package.json:10` → `network/generate.sh`.

No forma parte de cada arranque: se ejecuta **una vez** y deja en `network/data/` todo lo que los
nodos necesitan. Está explicada en detalle en [GUIA_RED_PRIVADA.md §5.2](GUIA_RED_PRIVADA.md); aquí
va el resumen por líneas, porque las fases siguientes leen lo que escribe.

| Líneas de `generate.sh` | Qué hace | Escribe |
|---|---|---|
| 14-15 | `set -euo pipefail` (para ante cualquier error) y `cd` a `network/` | |
| 19 | Lee el `chainId` de la plantilla con `jq` | |
| 24-29 | Función `besu()`: usa `$BESU`, `besu` del PATH o la imagen de Docker | |
| 33 | `new_key()`: 32 bytes aleatorios (`openssl rand`), permisos `600` | |
| 35-41 | Si `data/` existe y no hay `--force`, **para** (no pisa claves) | |
| 44-50 | Cuentas `admin` y `platform`: clave + dirección (`besu public-key export-address`) | `data/accounts/*.key`, `*.address` |
| 55-57 | Copia la plantilla añadiendo `alloc` (saldo inicial de las dos cuentas) | `data/qbftConfigFile.json` (temporal) |
| 58-60 | `besu operator generate-blockchain-config`: genesis con los 4 validadores en `extraData` | `data/genesis.json` |
| 64-73 | Renombra las claves de los validadores a `validator1..4` (orden de dirección) | `data/validatorN/{key, key.pub, address}` |
| 74 | Borra los temporales | |
| 76-80 | Clave del nodo RPC (no validador) | `data/rpcnode/{key, key.pub}` |
| 86-95 | `enode()` y `enode_list()`: `enode://<pública>@<ip>:<puerto>` de los 5 nodos | |
| 96-106 | Para `local` y `docker`: allowlists y static nodes | `data/permissions-{local,docker}.toml`, `data/static-nodes-{local,docker}.json` |
| 108-119 | Variables para los demás scripts | `data/network.env` |

---

## Fase 1 · `npm run network:start`: del comando a 5 procesos

### 1.1 npm

```text
$ npm run network:start
```

1. **npm lee `package.json`**, línea 11: `"network:start": "network/local.sh start"`.
2. Lo ejecuta con `sh` desde `pt5-blockchain/`, con `node_modules/.bin` añadido al PATH (aquí no
   hace falta, pero es lo que hace npm con cualquier script).

### 1.2 `network/local.sh start`

**Preparación (se ejecuta siempre, sea cual sea el subcomando):**

| Línea | Código | Qué hace |
|---|---|---|
| 13 | `set -euo pipefail` | `-e`: si un comando falla, el script para. `-u`: usar una variable no definida es un error. `pipefail`: un pipe falla si falla cualquiera de sus comandos, no solo el último. |
| 14 | `cd "$(dirname "$0")"` | Se mueve a `network/`. Por eso todas las rutas son relativas (`data/...`), funciona lo llames desde donde lo llames, y la copia del laboratorio funcionó sin tocar nada. |
| 16 | `NODES=(validator1 … rpcnode)` | El **orden de arranque y de parada**. |
| 17 | `RUN=data/run-local` | Directorio del estado de ejecución del modo local. |
| 18 | `export BESU="${BESU:-besu}"` | El binario de Besu. Lo **exporta** para que lo herede `besu-node.sh`. |
| 20 | `rpc_port()` | Nombre del nodo → puerto RPC: `rpcnode` → 8545, `validatorN` → 8545+N. |
| 21 | `pid_of()` | Devuelve el PID **solo si** existe `<nodo>.pid` **y** el proceso vive (`kill -0` no mata: solo comprueba). |
| 22-25 | `rpc()` | `curl` con una petición JSON-RPC, 2 s de timeout. |

**El subcomando `start` (líneas 82-87):**

```bash
start)
  [ -f data/genesis.json ] || { echo "Falta network/data/: ejecuta ./generate.sh" >&2; exit 1; }   # 83
  for node in "${NODES[@]}"; do start_node "$node"; done                                          # 84
  wait_for_blocks                                                                                  # 85
  status                                                                                           # 86
```

- **83:** si no se ha hecho la fase 0, para con un mensaje claro.
- **84:** `start_node` para cada nodo, en el orden de la línea 16.

**`start_node` (líneas 27-33)**, por ejemplo para `validator2`:

| Línea | Código | Qué hace |
|---|---|---|
| 28 | `if pid_of "$1" …; then … return; fi` | Si ya está en marcha, no lanza otro. Así `start` se puede repetir sin duplicar nodos. |
| 29 | `mkdir -p "$RUN"` | Crea `data/run-local/` si no existe. |
| 30 | `nohup ./besu-node.sh "$1" local > "$RUN/$1.log" 2>&1 &` | Lanza el nodo **en segundo plano** (`&`). `nohup` lo protege de SIGHUP, así sobrevive si cierras la terminal. La salida estándar y la de errores van a `validator2.log`. |
| 31 | `echo $! > "$RUN/$1.pid"` | `$!` = PID del último proceso lanzado en segundo plano. Se guarda en `validator2.pid`. |
| 32 | `echo "  $1 arrancado (pid $!, RPC …)"` | Lo que ves por pantalla. |

Salida real:

```text
  validator1 arrancado (pid 146431, RPC 127.0.0.1:8546)
  validator2 arrancado (pid 146434, RPC 127.0.0.1:8547)
  validator3 arrancado (pid 146438, RPC 127.0.0.1:8548)
  validator4 arrancado (pid 146443, RPC 127.0.0.1:8549)
  rpcnode arrancado (pid 146447, RPC 127.0.0.1:8545)
```

Los cinco se lanzan casi a la vez: `start_node` no espera a que el nodo arranque, solo lo lanza.

**Ficheros escritos en esta fase:** `data/run-local/<nodo>.pid` y `data/run-local/<nodo>.log`
(vacío de momento).

### 1.3 La cadena de procesos: por qué el PID guardado es el de Besu

```mermaid
flowchart LR
  A["nohup ./besu-node.sh validator2 local<br/>PID 146434"] -->|"exec (línea 67)"| B["bin/besu (script de arranque)<br/>mismo PID 146434"]
  B -->|"exec java (última línea de bin/besu)"| C["java … org.hyperledger.besu.Besu<br/>mismo PID 146434"]
```

`exec` **sustituye** el programa del proceso sin crear uno nuevo: el PID no cambia. Hay dos `exec`
seguidos: el de `besu-node.sh` y el de `bin/besu`, que termina con `exec "$JAVACMD" "$@"`. Por
eso el PID de `validator2.pid` es directamente el de la máquina virtual de Java que ejecuta Besu.
Cuando `local.sh stop` haga `kill` a ese PID, la señal llega a Besu y no a un script intermedio
(fase 11).

---

## Fase 2 · `besu-node.sh`: de nombre de nodo a línea de comandos

Se ejecuta cinco veces en paralelo, una por nodo. Seguimos la de `validator2`.

| Línea | Código | Valor en validator2 | Qué hace |
|---|---|---|---|
| 12-13 | `set -euo pipefail` y `cd` | | Igual que en `local.sh` |
| 15 | `NODE="${1:?uso…}"` | `validator2` | `:?`: si falta el argumento, error con el mensaje de uso |
| 16 | `MODE="${2:?…}"` | `local` | |
| 18 | `BESU="${BESU:-besu}"` | heredado de `local.sh` | |
| 20-23 | `case "$NODE"` → `IDX` | `1` | Índice del nodo: validator1=0 … validator4=3, rpcnode=4 |
| 24 | `[ -f "$DATA/genesis.json" ]` | | Comprobación de seguridad |
| 26 | `source "$DATA/network.env"` | | **Lee** `network.env`: define `BOOTNODE_LOCAL`, `BOOTNODE_DOCKER`, direcciones… |
| 28 | `RUN="$DATA/run-$MODE/$NODE"` | `data/run-local/validator2` | Directorio propio, separado por modo |
| 29 | `mkdir -p "$RUN"` | | |
| 32 | `[ -f "$RUN/permissions.toml" ] \|\| cp …` | ya existía | **Solo la primera vez** copia `permissions-local.toml`. Después se conserva la copia del nodo, porque Besu puede haberla modificado por API |
| 34-37 | rama `local` | P2P `127.0.0.1:30304`, RPC `127.0.0.1:8547`, métricas `9546` | Puertos derivados de `IDX`; `BOOTNODE=$BOOTNODE_LOCAL` |
| 38-41 | rama `docker` | (no se usa aquí) | Fase 12 |
| 46-47 | `APIS=…` | `ETH,NET,WEB3,QBFT,ADMIN,PERM,TXPOOL` | El rpcnode no tiene `ADMIN` ni `PERM` |
| 49-63 | `ARGS=( … )` | | Monta el array de parámetros |
| 65 | `[ "$NODE" = validator1 ] \|\| ARGS+=(--bootnodes=…)` | se añade | Todos menos el propio bootnode |
| 67 | `exec "$BESU" "${ARGS[@]}"` | | Se convierte en Besu (fase 1.3) |

**Lo que Besu recibe de verdad** (obtenido con `BESU=echo ./besu-node.sh validator2 local`, que
imprime el comando en vez de ejecutarlo):

```text
--genesis-file=data/genesis.json
--node-private-key-file=data/validator2/key
--data-path=data/run-local/validator2/db
--sync-mode=FULL
--p2p-host=127.0.0.1
--p2p-port=30304
--static-nodes-file=data/static-nodes-local.json
--discovery-mode=V4
--min-gas-price=0
--permissions-nodes-config-file-enabled
--permissions-nodes-config-file=data/run-local/validator2/permissions.toml
--permissions-accounts-config-file-enabled
--permissions-accounts-config-file=data/run-local/validator2/permissions.toml
--rpc-http-enabled
--rpc-http-host=127.0.0.1
--rpc-http-port=8547
--rpc-http-api=ETH,NET,WEB3,QBFT,ADMIN,PERM,TXPOOL
--host-allowlist=localhost,127.0.0.1,validator2
--metrics-enabled
--metrics-host=127.0.0.1
--metrics-port=9546
--bootnodes=enode://f508e017…@127.0.0.1:30303
```

Diferencias con los otros nodos:

| Nodo | `--p2p-port` | `--rpc-http-port` | `--metrics-port` | APIs | `--bootnodes` |
|---|---|---|---|---|---|
| validator1 | 30303 | 8546 | 9545 | con ADMIN, PERM | **no** (es el bootnode) |
| validator2 | 30304 | 8547 | 9546 | con ADMIN, PERM | validator1 |
| validator3 | 30305 | 8548 | 9547 | con ADMIN, PERM | validator1 |
| validator4 | 30306 | 8549 | 9548 | con ADMIN, PERM | validator1 |
| rpcnode | 30307 | **8545** | 9549 | sin ADMIN, PERM | validator1 |

Para qué sirve cada parámetro: [GUIA_RED_PRIVADA.md §5.4](GUIA_RED_PRIVADA.md).

---

## Fase 3 · Dentro de Besu: el arranque de un nodo

Ya no es código nuestro: es Besu leyendo **nuestros ficheros**. Este es el log real de
`validator1` (`data/run-local/validator1.log`), con los colores quitados y recortado:

| Hora | Línea del log | Qué significa | Fichero implicado |
|---|---|---|---|
| 12:07:14.756 | `Starting Besu` | La JVM ha arrancado. Hasta aquí ~1 s | |
| 12:07:17.986 | `RPC HTTP JSON-RPC config: … port=8546, host=127.0.0.1` | Ha leído y validado los parámetros | |
| 12:07:17.991 | `WARN Forcing --bonsai-limit-trie-logs-enabled=false…` | **Informativo.** Bonsai (el formato de almacenamiento) no puede podar historial con `--sync-mode=FULL` | |
| 12:07:18.371 | `Connecting to 5 static nodes.` | **Ha leído** `static-nodes-local.json`: 5 enodes (uno es él mismo, que ignora) | `data/static-nodes-local.json` |
| 12:07:18.399-405 | `WARN Forcing price bump … to 0` / `tx-pool-min-gas-price=0` | **Informativos.** Consecuencia de `zeroBaseFee` y `--min-gas-price=0`: gas gratis | `genesis.json` |
| 12:07:18.568 | Recuadro `Besu version 26.10.2 … Network Id: 202611 … Data storage: Bonsai … Sync mode: Full … RPC HTTP APIs: ETH,NET,WEB3,QBFT,ADMIN,PERM,TXPOOL` | Resumen de la configuración. **Network Id 202611** viene del genesis | `data/genesis.json` |
| 12:07:18.628 | `Existing version data detected` | Hay una base de datos de antes: **reanuda** la cadena | `run-local/validator1/db/VERSION_METADATA.json` |
| 12:07:18.928 → 12:07:21.464 | `Loading network trusted setup … kzg-trusted-setups/mainnet.txt` | Carga los parámetros criptográficos de Cancun (KZG, EIP-4844). **Es lo más lento del arranque: 2,5 s** | |
| 12:07:21.484 | `Loaded public key 0xf508e017…` | **Ha leído su clave de nodo.** Esa pública es la de su enode | `data/validator1/key` |
| 12:07:21.658 | `Protocol schedule created with milestones: [Cancun:0]` | Ha interpretado las forks del genesis: **Cancun desde el bloque 0** | `data/genesis.json` |
| 12:07:21.698 | `Existing database at …/db` | Abre RocksDB (la base de datos de la cadena) | `run-local/validator1/db/` |
| 12:07:22.601 | `Enabling transaction pool` | Crea el **txpool** (cola de transacciones pendientes) | |
| 12:07:22.631 | `QBFT is configured, creating initial sync for BFT` | Ha visto `"qbft"` en el genesis: el consenso será QBFT | `data/genesis.json` |
| 12:07:22.683 | `Resolved 0 bootnodes.` | validator1 **no tiene** `--bootnodes`: es el bootnode. Los demás dicen `Resolved 1 bootnodes.` | |
| 12:07:22.737 | `Peer discovery mode: V4` | `--discovery-mode=V4` | |
| 12:07:23.130 | `Starting metrics http service on 127.0.0.1:9545` | Métricas Prometheus | |
| 12:07:23.397 | `JSON-RPC service started and listening on 127.0.0.1:8546` | **Desde aquí se le puede preguntar por RPC** | |
| 12:07:23.442 | `P2P RLPx agent started and listening on …:30303` | Escucha conexiones P2P (TCP) | |
| 12:07:23.507 | `P2P peer discovery agent started … :30303` | Escucha descubrimiento (UDP, mismo puerto) | |
| 12:07:23.510 | `Enode URL enode://f508e017…@127.0.0.1:30303` | Su enode. **Debe coincidir** con el de `permissions.toml` y `static-nodes` | |
| 12:07:23.513 | `Node address 0x0d8dd2cb…166a` | La dirección derivada de su clave = la de `data/validator1/address` = la que está en `extraData` | |
| 12:07:23.556 | `Supported capabilities: [eth/68…71], [istanbul/100], [snap/1]` | Subprotocolos P2P. **`istanbul/100`** es el de los mensajes de consenso BFT | |
| 12:07:23.566 | `Starting BFT mining coordinator following initial sync` | Prepara el participante QBFT | |
| 12:07:23.713 | `Unable to find sync target. Waiting for 5 peers minimum.` | Aún no tiene peers. Ver fase 4 | |
| 12:07:23.718 | `Ethereum main loop is up.` | **Arranque terminado: ~9 s** | |

**Ficheros que Besu crea al arrancar** (en `run-local/validator1/db/`):

- `besu.ports` y `besu.networks`: los puertos e IPs que está usando. Contenido real:
  ```text
  #This file contains the ports used by the running instance of Besu. This file will be deleted after the node is shutdown.
  discovery=30303
  json-rpc=8546
  metrics=9545
  p2p=30303
  ```
  **Se borran al apagar** (fase 11). Si los ves con el nodo parado, el nodo murió sin cerrarse bien.
- `database/` (RocksDB: ficheros `.sst` y `.blob`), `caches/`, `DATABASE_METADATA.json`
  (`{"v2": {"format": "BONSAI", "version": 4}}`) y `VERSION_METADATA.json`
  (`{"besuVersion": "26.10.2"}`). Ya existían de arranques anteriores.

El **rpcnode** hace lo mismo (`Loaded public key 0x0f9f9e2c…`, `Node address 0xfa09b9fd…`,
`Resolved 1 bootnodes.`, RPC en `127.0.0.1:8545`, P2P en `30307`). Llega unos 2,5 s más tarde,
probablemente porque los 5 arranques compiten por la CPU. No tiene nada de consenso que preparar:
solo importa bloques.

---

## Fase 4 · Los nodos se encuentran y se ponen al día

```mermaid
sequenceDiagram
  participant V1 as validator1 :30303
  participant V2 as validator2 :30304
  participant R as rpcnode :30307

  Note over V1,R: 12:07:23-26: cada nodo abre su puerto P2P
  V2->>V1: TCP + handshake RLPx (cifrado, autenticado con las claves de nodo)
  V1->>V1: ¿el enode de V2 está en MI permissions.toml (nodes-allowlist)?
  V1-->>V2: sí → conexión aceptada
  V2->>V1: STATUS (eth): networkId 202611, hash del genesis, mejor bloque 248
  V1-->>V2: STATUS: mismos valores → misma red
  R->>V1: igual (static node + bootnode)
  R->>V2: igual (static node)
  Note over V1,R: cada nodo repite esto con los otros 4 → malla completa de 10 enlaces
```

Lo que leen los nodos en esta fase:

| Fichero | Lo usa | Para |
|---|---|---|
| `data/static-nodes-local.json` | cada nodo, al arrancar | lista de los 5 enodes a los que conectarse **y reconectarse siempre** |
| `data/network.env` → `BOOTNODE_LOCAL` | validator2-4 y rpcnode (`--bootnodes`) | descubrimiento: preguntar a validator1 por otros nodos |
| `data/run-local/<nodo>/permissions.toml` → `nodes-allowlist` | cada nodo, en cada conexión **entrante y saliente** | rechazar cualquier enode que no esté |

**Sincronización.** Todos los nodos tenían la cadena hasta el bloque 248 (estaba en disco), así que
no hay nada que descargar. El log de validator1 muestra la transición:

```text
12:07:28.760  BftMiningCoordinator | Stopping BFT mining coordinator while we are syncing
12:07:29.255  BftProcessor         | Shutting down BFT event processor
12:07:29.373  BftMiningCoordinator | Starting BFT mining coordinator following sync
```

Al conectar con los peers, Besu comprueba un momento si va por detrás: para el consenso, ve que
está al día y lo vuelve a activar. Un validador **no vota mientras se sincroniza**, para no votar
sobre un estado viejo. Si un nodo hubiera estado parado mucho tiempo, aquí descargaría y
ejecutaría los bloques que le faltan (`--sync-mode=FULL`) antes de volver a votar.

---

## Fase 5 · El consenso arranca: primer bloque nuevo

```text
validator2  12:07:29.629  QbftRound | Importing proposed block to chain. round=ConsensusRoundIdentifier{Sequence=249, Round=1}, hash=0x091144fb…
validator2  12:07:29.698  Produced #249 (09114…00544) | 0 tx | 0 pending | 0 (0.0%) gas in 0.192s
validator1  12:07:29.660  Imported empty block #249 / 0 tx / 0 pending / 0 (0.0%) gas / (0x091144f…)
rpcnode     12:07:29.795  PersistBlockTask | Imported empty block #249 / 0 tx / 0 om / 0 (0.0%) gas / (0x091144fb…)
```

Cómo se lee:

- **`Sequence=249`** es la altura (el número de bloque) y **`Round=1`** es la ronda. **La ronda 0
  falló**: cuando empezó, no todos los validadores estaban listos, así que no hubo quórum, venció el
  timeout y se pasó a la ronda 1. Es lo esperable en un arranque.
- **validator2 es el proponente** (`Produced`). Los demás importan el bloque (`Imported`) cuando
  reúne 3 sellos COMMIT.
- **El rpcnode importa más tarde** (+0,1 s): no participa en la votación; recibe el bloque ya
  terminado por P2P, verifica los sellos de `extraData` y lo ejecuta.
- **Bloques vacíos (`empty`, `0 tx`)**: QBFT produce un bloque cada 2 s aunque no haya
  transacciones.

**La rotación de proponentes**, sacada de los logs de esta ejecución:

| Bloque | Proponente |
|---|---|
| 249, 253, 281 | validator2 |
| 282 | validator3 |
| 335 | validator4 |

Los validadores se turnan en orden de dirección (`0x0d8d…` v1, `0x5e59…` v2, `0x6c28…` v3,
`0xb2eb…` v4). Cuando una ronda falla, pasa el turno al siguiente.

---

## Fase 6 · `local.sh` confirma que la red está viva

Mientras pasa todo lo anterior, `local.sh` está en `wait_for_blocks` (línea 85):

```bash
wait_for_blocks() {                                                         # 66
  printf 'Esperando bloques'
  local first=""
  for _ in $(seq 1 90); do                                                  # 69: máximo 90 intentos
    local b
    b=$(rpc 8545 eth_blockNumber | jq -r '.result // empty' 2>/dev/null || true)   # 71
    if [ -n "$b" ]; then
      if [ -z "$first" ]; then first=$((b))                                 # 73: primer número visto
      elif [ $((b)) -gt "$first" ]; then echo " ok (bloque $((b)))"; return; fi   # 74: ¡uno nuevo!
    fi
    printf '.'; sleep 1                                                     # 76
  done
  echo; echo "La red no produce bloques. Mira: ./local.sh logs validator1" >&2; exit 1   # 78
}
```

- **71:** pregunta al rpcnode `eth_blockNumber`. Mientras el rpcnode no ha abierto el RPC (hasta las
  12:07:25), `curl` falla; el `|| true` evita que `set -e` corte el script, y `b` queda vacío.
- **73:** la primera respuesta (≈12:07:26) es **248**: el último bloque en disco. **No demuestra
  nada**, porque el nodo contesta aunque no haya consenso.
- **74:** cuando aparece un número mayor (249, a las 12:07:29), los validadores **han alcanzado el
  quórum**. Ahora sí la red funciona.
- `$((b))`: la aritmética de bash convierte el hexadecimal `0xf9` en `249`.

Después, `status` (líneas 45-61) pregunta a cada nodo por su puerto, `eth_blockNumber` y
`net_peerCount`:

```text
Esperando bloques.................... ok (bloque 249)
NODO        ESTADO   BLOQUE   PEERS
validator1  activo   249      4
validator2  activo   249      4
validator3  activo   249      4
validator4  activo   249      4
rpcnode     activo   249      4
```

**4 peers en cada nodo** = malla completa. Total: 21,6 s desde el comando.

> Estas dos funciones se corrigieron al preparar esta traza: ver el [Anexo C](#anexo-c--fallos-encontrados-al-hacer-esta-traza).

---

## Fase 7 · Primer cliente: `network:check`

**Comando:** `npm run network:check` → `package.json:15` →
`hardhat run scripts/check-network.js --network ecochain`.

### 7.1 Cómo Hardhat llega a la red

1. Hardhat carga **`hardhat.config.js`**:
   - **Línea 1:** `hardhat-toolbox`, que trae ethers.js.
   - **Línea 2:** `dotenv`, que lee `.env` si existe (el log dice `injected env (0) from .env`).
   - **`--network ecochain`** elige el bloque de las líneas 24-33.
2. **Línea 25:** URL `ECOCHAIN_RPC_URL` o `http://127.0.0.1:8545`. En la traza se usó el proxy:
   `ECOCHAIN_RPC_URL=http://127.0.0.1:8555`.
3. **Líneas 28-31:** `ecochainKey()` (líneas 9-13) busca la variable de entorno y, si no existe,
   **lee** `network/data/accounts/admin.key` y `platform.key`. `.filter(Boolean)` descarta las que no
   existan. Hardhat crea dos *signers* en memoria: `[0]` admin y `[1]` platform. **Las claves nunca
   salen del proceso**: solo viajan las firmas.
4. **Línea 26:** `chainId: 202611`. **Línea 32:** `gasPrice: 0` para todas las transacciones.

### 7.2 Las 15 llamadas, en orden

| # | Línea de `check-network.js` | Método JSON-RPC | Respuesta real | Qué es |
|---|---|---|---|---|
| 1-2 | 7 (`getNetwork`) | `eth_chainId` | `0x31773` (202611) | ethers confirma la red; coincide con el `chainId` de la config |
| 3 | 8 (`getBlock("latest")`) | `eth_getBlockByNumber ["latest", false]` | bloque `0x109` (265), con `mixHash 0x6374…` | `false` = solo hashes de las transacciones, no su contenido |
| 4 | 11 | `qbft_getValidatorsByBlockNumber ["latest"]` | 4 direcciones | API QBFT del rpcnode. Línea 12: `⌊(4-1)/3⌋ = 1` caído tolerado |
| 5 | 14 | `net_peerCount` | `0x4` | |
| — | 17 | — | — | Espera 6 s **sin llamar a nada** |
| 6 | 18 | `eth_getBlockByNumber ["latest", false]` | bloque `0x10c` (268) | 3 bloques en 6 s → uno cada 2,0 s. `last.miner` = proponente (validator1) |
| 7-8 | 26-28 | `eth_getBalance` (admin, platform) | `0xd3c21bcecceda1000000` | El `alloc` del genesis: 10²⁴ wei = 1.000.000 ETH. **No ha bajado**: el gas es gratis |
| 9 | 31-33 | `eth_getTransactionCount [outsider, "pending"]` | `0x0` | ethers prepara la tx de la cuenta aleatoria: necesita el nonce |
| 10 | 33 | `eth_chainId` | | lo vuelve a comprobar antes de firmar |
| 11 | 33 | `eth_gasPrice` | `0x0` | |
| 12 | 33 | `eth_getBlockByNumber latest` | | ¿la red tiene `baseFeePerGas`? (EIP-1559) |
| 13 | 33 | `eth_maxPriorityFeePerGas` | `0x0` | |
| 14 | 33 | `eth_blockNumber` | | |
| 15 | 33 | `eth_sendRawTransaction ["0x02f865…"]` | **error `-32007`: `Sender account not authorized to send transactions`** | El rpcnode recupera el remitente de la firma, ve que no está en `accounts-allowlist` y la **rechaza antes del txpool**. Nunca llega a los validadores ni a un bloque |

Detalle: esta transacción empieza por `0x02` (tipo 2, EIP-1559). Esa cuenta es un `Wallet` de
ethers, fuera de Hardhat, que no hereda el `gasPrice: 0` de la configuración. Ethers ve que la red
soporta EIP-1559 y la construye así. Las de admin y platform, en cambio, salen como **tipo 0
(legacy)**, porque Hardhat les pone `gasPrice` (fase 9).

Salida real:

```text
Red ecochain: chainId 202611, bloque 265
Validadores QBFT (4), toleran 1 caído(s):
   0x0d8dd2cbc2bff4de6dba7ff49074b79ccd4f166a
   0x5e59b1be4b17c58b1791612d8dc905e71afd9c66
   0x6c283c00d4880d298d43727bbf08dc49bac0b44c
   0xb2eb85928a93dbb35414c100532b1fc43bb81eef
Peers del nodo RPC: 4
Bloques en 6 s: 3 (uno cada ~2.0 s)
Proponente del último bloque: 0x0d8DD2cbC2bff4DE6DBA7fF49074b79ccD4F166A
Saldo admin 0x7741E13EeAc81aE018b0C36287e0e862857e664f: 1000000.0 ETH
Saldo platform 0x05bbE2A14606480574C9d19d3a494D977B868398: 1000000.0 ETH
Cuenta no autorizada 0x63A1Ed9e6a8F019eAc5De53DFb070f58aff289a0 rechazada: "Sender account not authorized to send transactions"
```

---

## Fase 8 · Despliegue del contrato: `deploy:ecochain`

**Comando:** `npm run deploy:ecochain` → `package.json:16` → `hardhat run scripts/deploy.js --network ecochain`.

**Antes de conectarse**, Hardhat **lee** el contrato compilado
`artifacts/contracts/EcoChainRegistry.sol/EcoChainRegistry.json` (ABI + bytecode, generado por
`npm run compile` con `solidity 0.8.24` y `evmVersion cancun`, líneas 16-21 de la config).

### 8.1 El script, línea a línea

| Línea | Código | Qué hace |
|---|---|---|
| 12 | `const [admin, platform] = await ethers.getSigners()` | Los dos signers de la config |
| 13 | `if (!platform) throw …` | Si falta `platform.key`, para |
| 14 | `encodeBytes32String("PLATFORM")` | `0x504c4154464f524d0000…` (el texto "PLATFORM" en ASCII, completado con ceros hasta 32 bytes) |
| 15 | `getNetwork()` | `eth_chainId` |
| 21 | `getContractFactory("EcoChainRegistry", admin)` | Bytecode + ABI, ligado a admin (firmará admin) |
| 22 | `factory.deploy(platform.address, platformCompanyId)` | **Transacción 1: creación del contrato** |
| 23-25 | `deploymentTransaction()`, `waitForDeployment()`, `wait()` | Espera el recibo |
| 29-30 | `setIssuer(vectors.issuer, true)` | **Transacción 2**: registra el emisor de los DPP de ejemplo (`test-vectors/vectors.json`) |
| 33-46 | `deployment = {…}`; `writeFileSync` | **Escribe `deployments/ecochain.json`** |

### 8.2 Las llamadas JSON-RPC de la creación del contrato

| # | Hora | Método | Respuesta | Qué es |
|---|---|---|---|---|
| 1-2 | 12:08:26.556 | `eth_chainId` | `0x31773` | |
| 3 | .586 | `eth_blockNumber` | `0x115` (277) | |
| 4 | .594 | `eth_estimateGas {from: admin, data: 0x6080…}` | `0x2f703f` (3.108.927) | El nodo **simula** el despliegue para calcular el gas. No hay `to`: es una creación |
| 5 | .657 | `eth_getTransactionCount [admin, "pending"]` | `0x2` | **Nonce 2**: admin ya había hecho 2 transacciones en esta cadena (el despliegue del bloque 47 y su `setIssuer`). En una red recién generada sería 0 |
| 6 | .664 | `eth_chainId` | | |
| 7 | .722 | `eth_sendRawTransaction ["0xf940db02…"]` | hash `0xbf8a0cf9…` | **La transacción firmada.** Responde en 28 ms con el hash: «aceptada en el txpool», todavía no ejecutada |
| 8 | .757 | `eth_getTransactionByHash` | `blockNumber: null` | Está pendiente |
| 9-10 | .793 | `eth_getTransactionReceipt` | `null` | Todavía no hay bloque |
| 11 | .816 | `hardhat_metadata` | error `-32601 Method not found` | Hardhat pregunta si el nodo es una red Hardhat. Besu no conoce el método: **normal**, se ignora |
| 12 | 27.341 | `eth_getTransactionReceipt` | `null` | Sondea cada ~500 ms |
| 13 | 27.854 | `eth_getTransactionReceipt` | **recibo** (bloque `0x116` = 278) | **Confirmada en 1,1 s** |
| 14-16 | | `eth_blockNumber`, recibo otra vez | | `waitForDeployment` y `wait()` comprueban cada uno por su lado |

### 8.3 La transacción de creación, por dentro

```text
tipo 0 (legacy) · nonce 2 · gasPrice 0 · gasLimit 3.108.927 · to = (vacío) · value 0
data = 16.522 bytes = 16.458 de bytecode de inicialización + 64 de argumentos del constructor
        (platform.address y "PLATFORM", cada uno en 32 bytes)
firma (v, r, s) de admin, con chainId 202611 dentro (EIP-155)
```

- **`to` vacío = crear un contrato.** La EVM ejecuta el `data` como código de inicialización. Ese
  código ejecuta el **constructor** y devuelve el código definitivo del contrato, que queda guardado.
- **La dirección del contrato no la elige nadie:** es `keccak256(rlp([remitente, nonce]))[12:]`.
  Comprobado: `getCreateAddress(admin, nonce 2) = 0x97E99b97158cAD7cE02da9081B5388385e59B764`,
  exactamente la del recibo.

**Qué ejecuta la EVM** (`contracts/EcoChainRegistry.sol`):

| Línea | Código | Efecto en el estado | Evento (log) |
|---|---|---|---|
| 51 | `constructor(address relayer, bytes32 companyId) ERC20("EcoChain Token", "ECO")` | nombre y símbolo del token | |
| 52 | `_grantRole(DEFAULT_ADMIN_ROLE, msg.sender)` | admin = administrador | `RoleGranted` (log 0) |
| 53 → 76-91 | `_setCompany(companyId, relayer, true)` | 77-78: comprobaciones · 81: la cuenta no estaba asignada · 82: `companyIdOf[platform] = "PLATFORM"` · 83: `registeredCompanies["PLATFORM"] = true` · **84: `RELAYER_ROLE` para platform** | `RoleGranted` (log 1), `CompanySet` (log 2) |

**Recibo:** `status 1`, bloque 278, `gasUsed` 3.083.289 (menos que el estimado: la estimación
deja margen), `contractAddress 0x97e9…b764`, 3 logs.

### 8.4 `setIssuer` (transacción 2)

- **Llamadas:** `eth_estimateGas` (`0xbf54`), `eth_getTransactionCount` → **3** (el nonce ha
  subido), `eth_sendRawTransaction ["0xf8a703…"]`, y 5 consultas del recibo (4 vacías). Confirmada en el
  **bloque 279**, 1,6 s después.
- **Ejecución:** `setIssuer` (líneas 62-65). El modificador `onlyRole(DEFAULT_ADMIN_ROLE)` lo
  cumple admin, que es quien firma. La línea 63 pone `trustedIssuers[0xA17E…66E1] = true` y la 64
  emite `IssuerSet`. Gas: 48.593.

### 8.5 Fichero escrito

`deployments/ecochain.json`: red, chainId, `address`, `deployTx`, `deployBlock`, admin, platform y
companyId, y la fecha. **Es el único sitio donde queda la dirección del contrato**: lo leen
`interact.js`, y lo leerá la API (`CONTRACT_ADDRESS`). Está en `.gitignore`.

> En la traza, este fichero se sobrescribió con el contrato de la copia y después se restauró el
> tuyo (`0xC508…10fe`, bloque 47).

---

## Fase 9 · Llamadas al contrato: `interact:ecochain`

**Comando:** `npm run interact:ecochain` → `package.json:17`. Firma **platform**, el mismo papel
que tendrá la API.

### 9.1 El script

| Línea | Código | Qué hace |
|---|---|---|
| 12 | `require("../test-vectors/vectors.json")` | **Lee** el DPP de ejemplo: `dppKey`, `credentialDigest`, `signingHash` y la firma `v, r, s` del emisor `0xA17E…` |
| 18-20 | `readFileSync(deployments/ecochain.json)` | **Lee** la dirección del contrato |
| 22 | `const [, platform] = …getSigners()` | El segundo signer |
| 23 | `getContractAt("EcoChainRegistry", address, platform)` | Objeto contrato: ABI (del artifact) + dirección + firmante |
| 24 | `citizen = CITIZEN_ADDRESS o 0x…c1c1` | El ciudadano **no firma nada** |
| 28 | `getAnchor(v1.dppKey, 1) === ZeroHash` | **Lectura** (`eth_call`): ¿ya está anclado? |
| 29-31 | `anchorDppSigned(…)` + `wait()` | **Transacción 1** |
| 36 | `signerOf(dppKey, 1)` | Lectura |
| 38 | `recycled(dppKey)` | Lectura: ¿ya cobró? |
| 39-40 | `recordRecycling(dppKey, citizen, 10)` + `wait()` | **Transacción 2** |
| 45-46 | `balanceOf`, `totalSupply` | Lecturas |

Las líneas 28 y 38 hacen el script **idempotente**: si lo repites, lee, ve que ya está hecho y no
envía nada.

### 9.2 Las llamadas JSON-RPC (31 en total)

| # | Método | Respuesta | Línea | Qué es |
|---|---|---|---|---|
| 1 | `eth_chainId` | | | |
| 2 | `eth_call {to: contrato, data: getAnchor(…)}` | `0x00…00` | 28 | No anclado → hay que anclar |
| 3-4 | `eth_blockNumber`, `eth_estimateGas` | `0x360f5` (221.429) | 29 | Simulación: si fuera a revertir, **fallaría aquí** sin gastar nada |
| 5 | `eth_getTransactionCount [platform, "pending"]` | `0x2` | 29 | |
| 7 | `eth_sendRawTransaction ["0xf9018902…"]` | `0xe1546faa…` | 29 | |
| 8-15 | `getTransactionByHash`, `hardhat_metadata` y 6 consultas del recibo (5 vacías) | recibo en el bloque **281** | 31 | 2,1 s |
| 17 | `eth_call signerOf(…)` | `0x…a17e7532…66e1` | 36 | El firmante que recuperó `ecrecover` |
| 18 | `eth_call recycled(…)` | `0x…00` (false) | 38 | |
| 19-21 | `eth_blockNumber`, `eth_estimateGas`, `eth_getTransactionCount` | `0x17bdf` (97.247), nonce `0x3` | 39 | |
| 22 | `eth_sendRawTransaction ["0xf8c80380…"]` | `0x59ee42f0…` | 39 | |
| 23-28 | `getTransactionByHash` y 5 consultas del recibo (4 vacías) | recibo en el bloque **282** | 40 | 1,6 s |
| 29-31 | `eth_blockNumber`, `eth_call balanceOf`, `eth_call totalSupply` | `0x…0a` (10), `0x…0a` (10) | 45-46 | |

### 9.3 La transacción `recordRecycling`, byte a byte

Esto es exactamente lo que viaja por la red (el parámetro de `eth_sendRawTransaction`):

```text
f8c8                                         lista RLP de 200 bytes (transacción legacy, tipo 0)
  03                                         nonce = 3
  80                                         gasPrice = 0          (0x80 = cadena vacía = 0)
  83 017bdf                                  gasLimit = 97.247     (el estimateGas)
  94 97e99b97158cad7ce02da9081b5388385e59b764   to = el contrato (20 bytes)
  80                                         value = 0             (no se envía ETH)
  b864                                       data, 100 bytes:
     0e384e64                                  selector = keccak256("recordRecycling(bytes32,address,uint256)")[0:4]
     567e0890…218500f8bf3e                     arg 1: dppKey (bytes32)
     000…0000000000c1c1                        arg 2: citizen (address, rellenado a 32 bytes)
     000…000000000000000a                      arg 3: amount = 10
  83 062f09                                  v = 405.257 = 202611·2 + 35 + 0   ← EIP-155: el chainId va en la firma
  a0 ffb8fc02…0678                           r (32 bytes)
  a0 17263b4e…c381                           s (32 bytes)

hash de la transacción = keccak256(todo lo anterior) = 0x59ee42f03d3479e7063c03b5831364d61b54ff50e7a1851f49f1658e942f2a2d
```

Fíjate:

- **No hay campo `from`.** El remitente se **recupera de la firma** (`v, r, s`). No hay usuario ni
  contraseña: la identidad *es* la firma.
- **El chainId está dentro de `v`.** Una transacción firmada para 202611 no vale en ninguna otra
  red (protección contra *replay*).
- **`gasPrice 0`** viene de `hardhat.config.js:32`. Como Hardhat fija `gasPrice`, la transacción es
  legacy (tipo 0).

### 9.4 Qué pasa dentro de la red con esa transacción

```mermaid
sequenceDiagram
  autonumber
  participant H as interact.js
  participant R as rpcnode
  participant V3 as validator3 (proponente del 282)
  participant V as validator1, 2, 4

  H->>R: eth_sendRawTransaction (12:08:33.694)
  R->>R: descodifica el RLP, chainId 202611 OK, recupera el remitente → platform
  R->>R: permissions.toml: ¿platform en accounts-allowlist? sí
  R->>R: nonce 3 = siguiente de platform, gasPrice 0 ≥ min-gas-price 0 → al txpool
  R-->>H: hash 0x59ee… (6 ms)
  R->>V3: difunde la tx por P2P (protocolo eth)
  R->>V: difunde la tx por P2P
  Note over V3: 12:08:35.001 empieza a construir el bloque 282
  V3->>V3: ejecuta la tx en la EVM (96.282 gas) y arma el bloque
  V3->>V: PROPOSAL → PREPARE → COMMIT (istanbul/100)
  Note over V3: 12:08:35.110 Produced #282, 1 tx, 96.282 gas, en 0.106 s
  V->>V: cada validador re-ejecuta el bloque e importa (12:08:35.109-.121)
  V3->>R: el bloque final por P2P
  R->>R: verifica los sellos, ejecuta e importa (12:08:35.137)
  H->>R: eth_getTransactionReceipt (12:08:35.251) → recibo
```

Logs reales de ese bloque:

```text
validator3  12:08:35.110  Produced #282 (f361a.....83f8a)|    1 tx | 0 pending | 96,282 (0.0%) gas in 0.106s
validator1  12:08:35.109  Imported block #282 / 1 tx / 0 pending / 96,282 (0.0%) gas / (0xf361a9e6…)
validator2  12:08:35.121  Imported block #282 / 1 tx / 0 pending / 96,282 (0.0%) gas
validator4  12:08:35.120  Imported block #282 / 1 tx / 0 pending / 96,282 (0.0%) gas
rpcnode     12:08:35.137  Imported block #282 / 1 tx / 0 om / 96,282 (0.0%) gas … in 0.021s. Peers: 4
```

¿Por qué tardó 1,6 s? Llegó a las 33.694. El bloque 281 se cerró a las ~33.1, así que el siguiente
no empezó hasta las 35.001: **los bloques salen a intervalos fijos de 2 s**. Una transacción espera
de media ~1 s.

### 9.5 Qué ejecuta la EVM

**`recordRecycling`** (líneas 181-190), con `msg.sender = platform`:

| Línea | Código | Resultado |
|---|---|---|
| 183 | `onlyRole(RELAYER_ROLE)` | platform tiene el rol (constructor, línea 84) → sigue |
| 185 | `require(citizen != address(0), "zero address")` | `0x…c1c1` → sigue |
| 186 | `require(!recycled[dppKey], "already recycled")` | false → sigue |
| 187 | `recycled[dppKey] = true` | escritura en el almacenamiento |
| 188 | `_mint(citizen, amount)` | ERC20 (OpenZeppelin): `totalSupply += 10`, `balances[citizen] += 10` y **emite `Transfer(0x0, citizen, 10)`** (el *mint* es un Transfer desde la dirección cero) |
| 189 | `emit Recycled(dppKey, citizen, amount)` | segundo evento |

**`anchorDppSigned`** (bloque 281, 218.527 gas), líneas 109-125:

| Línea | Qué comprueba o hace |
|---|---|
| 119 | `onlyRole(RELAYER_ROLE)` → platform ✓ |
| 120 | `companyIdOf[platform] == "PLATFORM"` ✓ (constructor, línea 82) |
| 121 | `ecrecover(signingHash, v, r, s)` → `0xA17E…66E1`. Es el *precompile* 0x01 de la EVM: obtiene, de la firma ES256K del DPP, la dirección del emisor |
| 122 | `trustedIssuers[0xA17E…] == true` ✓ (lo puso `setIssuer` en la fase 8) |
| 123 → 128-150 | `_anchor`: 135 empresa de nuevo, 136 digest no vacío, 137 no anclado antes, 138 guarda el digest, 139-148 añade la etapa al historial (con `block.timestamp`), 149 `emit DppAnchored` |
| 124 | `signerOf[dppKey][1] = 0xA17E…` |

### 9.6 El recibo

```text
status 0x1 · blockNumber 282 · transactionIndex 0 · gasUsed 96.282 · effectiveGasPrice 0 · type 0x0
log 0  Transfer(from 0x0000…0000, to 0x…C1c1, value 10)
       topics[0] = 0xddf252ad…b3ef = keccak256("Transfer(address,address,uint256)")
       topics[1] = from, topics[2] = to          ← los parámetros "indexed" van en topics
log 1  Recycled(dppKey 0x567e…bf3e, citizen 0x…C1c1, amount 10)
       topics[0] = 0x4492970d…81de = keccak256("Recycled(bytes32,address,uint256)")
```

`topics[0]` identifica el tipo de evento. Los parámetros `indexed` (línea 46 del contrato:
`dppKey`, `citizen`) van en `topics`, y por eso se puede filtrar por ellos, por ejemplo «todos los
reciclajes de este ciudadano». `amount` va en `data`.

**Salida real:**

```text
Anclaje: tx 0xe1546faa… (bloque 281, gas 218527)
Firmante recuperado on-chain: 0xA17E753211146559fd95A0243107563C6b3a66E1
Reciclaje: tx 0x59ee42f0… (bloque 282, gas 96282)
Saldo de 0x000000000000000000000000000000000000C1c1: 10 ECO
Total emitido: 10 ECO
```

### 9.7 Lecturas (`eth_call`) frente a escrituras (transacciones)

| | `eth_call` (lectura) | `eth_sendRawTransaction` (escritura) |
|---|---|---|
| ¿Quién la ejecuta? | **Solo el rpcnode**, sobre su estado actual | **Todos los nodos**, dentro de un bloque |
| ¿Firma? | No | Sí |
| ¿Gasta nonce? ¿Crea bloque? | No | Sí |
| ¿Cuánto tarda? | 4-8 ms | ~1-2 s (hasta el siguiente bloque) |
| ¿Pasa por la allowlist? | No | Sí |
| Ejemplos | `getAnchor`, `recycled`, `balanceOf`, `totalSupply` | `anchorDppSigned`, `recordRecycling` |

---

## Fase 10 · La API se conecta y registra un reciclaje (web3.py)

> **Estado real:** el `BlockchainGateway` de PT2 **todavía no existe**. Hoy
> `pt2-dpp-api/backend/app/routers/recycling.py` deja la recompensa en `PENDING` («Blockchain
> simulada de momento»). Para documentar esta fase se ejecutó
> [tools/api_demo.py](tools/api_demo.py): un cliente en Python con **web3.py 8.0.0**, la misma
> librería prevista en `pt2-dpp-api/docs/interfaces.md` §2, que hace lo que hará el gateway según
> §2.3-2.4. Funcionó como se describe aquí.

### 10.1 Configuración (lo que la API tendrá en sus variables de entorno)

| Variable | Valor | De dónde sale |
|---|---|---|
| `RPC_URL` | `http://127.0.0.1:8545` (en Docker, `http://rpcnode:8545`) | el puerto del rpcnode |
| `CHAIN_ID` | `202611` | `genesis.json` |
| `CONTRACT_ADDRESS` | `deployments/ecochain.json` → `address` | fase 8 |
| `PLATFORM_PRIVATE_KEY` | `network/data/accounts/platform.key` (en K8s, un Secret) | fase 0 |
| `ABI_PATH` | `abi/EcoChainRegistry.json` | `npm run compile` |

### 10.2 El código y sus llamadas

**Conexión** (`api_demo.py:30-39`):

```python
w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 10}))   # 31: no conecta todavía
if not w3.is_connected(): …                                             # 32: → web3_clientVersion
if w3.eth.chain_id != CHAIN_ID: sys.exit("red equivocada")              # 34: → eth_chainId
platform = w3.eth.account.from_key(PLATFORM_KEY)                        # 36: en memoria, sin red
registry = w3.eth.contract(address=CONTRACT_ADDRESS, abi=ABI)           # 37: en memoria, sin red
```

- **`HTTPProvider` no abre ninguna conexión persistente.** JSON-RPC sobre HTTP es
  petición-respuesta: «conectarse» es simplemente poder hacer peticiones.
- **Línea 34, la comprobación más importante:** si `RPC_URL` apuntara por error a otra red, la API
  **no debe firmar nada**.

**Las 26 llamadas reales:**

| # | Línea | Método | Respuesta | Qué es |
|---|---|---|---|---|
| 1 | 32 | `web3_clientVersion` | `besu/v26.10.2/linux-x86_64/openjdk-java-25` | `is_connected()` |
| 2-3 | 34, 38 | `eth_chainId` | `0x31773` | |
| 4 | 38 | `eth_blockNumber` | `0x140` (320) | |
| 6 | 48 | `eth_call balanceOf(0x…c1c2)` | `0` | Saldo antes |
| 9 | 49 | `eth_call recycled(dppKey)` | `false` | ¿Ya cobró? En PT2 también lo comprueba la base de datos (`ALREADY_RECYCLED`) |
| 11 | 56 | `eth_getTransactionCount [platform, "pending"]` | `0x4` | Nonce. **`"pending"`** cuenta también las transacciones del txpool aún sin bloque |
| 13 | 53 | `eth_estimateGas` | `0x138db` (80.091) | `build_transaction` lo rellena |
| 15 | 60 | `eth_sendRawTransaction ["0xf8c80480…"]` | `0x815c56e5…` | **Aquí la API respondería al cliente HTTP: `reward.status = PENDING`** |
| 16-20 | 64 | `eth_getTransactionReceipt` × 5 | `null` × 4, después el recibo | `wait_for_transaction_receipt`, cada 0,5 s: **bloque 321** en ~2 s |
| 22 | 69 | `eth_call balanceOf` | `10` | |
| 25 | 73 | `eth_call recordRecycling(…)` | **error `3`: `Execution reverted (already recycled)`** | El reintento, **simulado** con `eth_call`: no gasta nonce ni crea bloque |
| 5, 7, 8, 10, 12, 14, 21, 23, 24, 26 | | `eth_chainId` | | web3.py lo pregunta antes de casi cada operación. Cuesta 2-7 ms; el gateway puede guardarlo en caché |

**Escritura** (`api_demo.py:53-61`):

```python
tx = registry.functions.recordRecycling(dpp_key, citizen, amount).build_transaction({
    "from": platform.address, "chainId": CHAIN_ID,
    "nonce": w3.eth.get_transaction_count(platform.address, "pending"),
    "gasPrice": 0,                                          # → transacción legacy, gas gratis
})
signed = platform.sign_transaction(tx)                      # 59: la firma, EN LA API, sin red
tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)   # 60
```

Es lo mismo que hizo Hardhat en la fase 9, en otro lenguaje. **La clave de platform nunca sale del
proceso de la API**: viaja la transacción ya firmada.

**Confirmación** (`api_demo.py:64-69`): `receipt.status == 1` → **`CONFIRMED`**; `0` → **`FAILED`**.
`registry.events.Recycled().process_receipt(receipt, errors=DISCARD)` extrae el evento `Recycled`
de los logs. `DISCARD` ignora el log `Transfer`, que no es de ese tipo (sin él, web3.py avisa con
`MismatchedABI`).

**El error del reintento** (`api_demo.py:72-75`): Besu devuelve `data = 0x08c379a0 …`:

```text
08c379a0                                 selector de Error(string): el formato estándar de require(…, "mensaje")
0000…0020                                posición del texto
0000…0010                                longitud = 16
616c72656164792072656379636c6564…        "already recycled" en ASCII
```

web3.py lo convierte en `ContractLogicError('Execution reverted (already recycled)')`. Es el
mensaje de la línea 186 del contrato.

**Salida real:**

```text
Conectado a http://127.0.0.1:8555: chainId 202611, bloque 320
Cuenta de la plataforma: 0x05bbE2A14606480574C9d19d3a494D977B868398
Saldo antes: 0 ECO
Enviada 0x815c56e5…  → la API respondería ya: reward.status = PENDING
Recibo: bloque 321, gas 79194, status 1 → CONFIRMED
Evento Recycled: dppKey=6e578f75…5b97 citizen=0x000000000000000000000000000000000000C1C2 amount=10
Saldo después: 10 ECO
Reintento rechazado por el contrato: ('Execution reverted (already recycled)', '0x08c379a0…')
```

### 10.3 Por qué el gas de la misma función cambia

| Ejecución | Gas | Huecos de almacenamiento que pasan de 0 a ≠0 |
|---|---|---|
| Fase 9 (primer reciclaje del contrato) | 96.282 | 3: `recycled[dppKey]`, `balances[c1c1]`, `totalSupply` |
| Fase 10, envase 1 (ciudadano nuevo) | 79.194 | 2: `recycled`, `balances[c1c2]` (`totalSupply` ya era 10) |
| Fase 10, envase 2 (mismo ciudadano) | 62.094 | 1: solo `recycled` |

Escribir un hueco **vacío** (`SSTORE` de 0 a ≠0) cuesta ~22.100 gas; modificar uno que ya tiene
valor, ~5.000. La diferencia, ~17.100, es justo la que hay entre filas. Con gas a precio 0 da igual
el coste, pero el **límite** sí importa: por eso se estima siempre antes de enviar.

### 10.4 Cómo encaja en PT2 (lo que falta implementar)

```mermaid
sequenceDiagram
  participant ML as Punto limpio (PT1)
  participant API as API PT2 (FastAPI)
  participant DB as PostgreSQL
  participant GW as BlockchainGateway (worker)
  participant R as rpcnode :8545

  ML->>API: POST deposits (QR + clasificación)
  API->>DB: depósito ACCEPTED, reward.status = PENDING
  API-->>ML: 201 (no espera a la blockchain)
  GW->>DB: lee los PENDING
  GW->>R: eth_call recycled(dppKey)
  GW->>R: eth_estimateGas + eth_getTransactionCount("pending")
  GW->>R: eth_sendRawTransaction (firmada con PLATFORM_PRIVATE_KEY)
  GW->>R: eth_getTransactionReceipt (hasta que exista)
  GW->>DB: reward_tx_hash, status CONFIRMED (status 1) o FAILED (revert)
```

---

## Fase 11 · `npm run network:stop`: el apagado

**Comando:** `npm run network:stop` → `package.json:12` → `network/local.sh stop` → línea 88:

```bash
stop) for node in "${NODES[@]}"; do stop_node "$node"; done ;;
```

**`stop_node`** (líneas 35-43), **en orden y de uno en uno**: validator1, 2, 3, 4 y rpcnode.

| Línea | Código | Qué hace |
|---|---|---|
| 37 | `if pid=$(pid_of "$1"); then` | **Lee** `<nodo>.pid` y comprueba que el proceso vive |
| 38 | `kill "$pid"` | Envía **SIGTERM** («termina, por favor»). No es `kill -9`: deja que Besu cierre ordenadamente |
| 39 | `for _ in $(seq 1 30); do kill -0 "$pid" … \|\| break; sleep 0.5; done` | Espera **hasta 15 s** a que el proceso desaparezca. Así no se pasa al siguiente nodo con este todavía escribiendo en disco |
| 40 | `echo "  $1 parado"` | |
| 42 | `rm -f "$RUN/$1.pid"` | **Borra** el `.pid` |

### 11.1 Qué hace Besu al recibir SIGTERM

La JVM ejecuta el *shutdown hook* de Besu (`BesuCommand-Shutdown-Hook`). Log real de validator1:

```text
12:10:22.033  BftProcessor            | Shutting down BFT event processor        ← deja de votar
12:10:22.036  DefaultSynchronizer     | Stopping synchronizer
12:10:22.038  NetworkRunner           | Stopping Network.
12:10:22.040  CompositePeerDiscoveryAgent | Stopping discovery ...               ← cierra el UDP
12:10:22.054  EthProtocolManager      | Stopping eth Subprotocol.               ← avisa a los peers y cierra conexiones
12:10:24.056  EthProtocolManager      | eth Subprotocol stopped.                 ← (2 s)
12:10:24.057  NetworkRunner           | Network stopped.
12:10:24.057  AutoTransactionLogBloomCachingService | Shutting down …
12:10:24.058  NatService              | No NAT environment detected …
```

Después Besu cierra RocksDB (vuelca a disco lo que tenga en memoria) y **borra `besu.ports` y
`besu.networks`**. Cada nodo tarda ~2,5 s, y el total fueron 12,8 s.

### 11.2 Qué le pasa a la red mientras se apaga

```mermaid
flowchart LR
  A["12:10:21.0<br/>bloque 335 (validator4)<br/>4/4 activos"] --> B["12:10:22<br/>se para validator1<br/>3/4: quórum OK<br/>pero el 336 le tocaba a validator1"]
  B --> C["el 336 espera el timeout<br/>de ronda (4 s)"]
  C --> D["12:10:24-26<br/>se para validator2<br/>2/4: SIN quórum"]
  D --> E["no se produce el 336<br/>la cadena queda en el 335"]
  E --> F["12:10:27 validator3 · 12:10:29 validator4<br/>12:10:32 rpcnode (termina a las 12:10:34)"]
```

Ningún nodo llegó al bloque 336, y es una buena demostración de QBFT:

- El proponente del 336 era **justo validator1**, el primero en pararse, así que la ronda 0 tenía
  que agotar su timeout de 4 s.
- Antes de que venciera, validator2 ya se estaba parando: con 2 de 4 no hay quórum.
- La red **se detiene limpiamente**: todos los nodos acaban con la **misma cadena hasta el 335**.

### 11.3 Qué queda en disco

```text
data/run-local/
├── validator1/                 se conserva
│   ├── db/                     la cadena hasta el bloque 335 (RocksDB)
│   │   ├── besu.ports          BORRADO al apagar
│   │   └── besu.networks       BORRADO al apagar
│   └── permissions.toml        se conserva
├── validator1.log              se conserva (el próximo start lo sobrescribe: ">" en la línea 30)
├── validator1.pid              BORRADO por local.sh (línea 42)
└── …                           igual para los otros cuatro
```

Comprobación final real:

```text
$ ./local.sh status
NODO        ESTADO   BLOQUE   PEERS
validator1  parado   -        -
…
rpcnode     parado   -        -
$ pgrep -fa besu
(nada)
```

En el siguiente `start`, Besu verá `Existing database` (fase 3), reanudará desde el bloque 335 y el
primer bloque nuevo será el 336. Para empezar desde 0: `npm run network:reset`, que hace lo mismo
que `stop` y además `rm -rf data/run-local` (líneas 93-97).

---

## Fase 12 · Qué cambia en modo Docker

> ⚠️ **No ejecutado**: no había Docker en la máquina. Se ha comprobado la sintaxis del compose y los
> argumentos que genera `besu-node.sh <nodo> docker`. Las fases 3 a 11 son iguales: cambian solo el
> arranque, las direcciones y la parada.

| Fase | Modo local | Modo Docker |
|---|---|---|
| Arranque | `local.sh start` → `nohup besu-node.sh <nodo> local &` | `HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d`: Docker crea la red `ecochain` (`172.30.20.0/24`) y 5 contenedores con `entrypoint: besu-node.sh` y `command: [<nodo>, docker]` |
| `besu-node.sh` | rama `local` (34-37) | rama `docker` (38-41): `P2P_HOST=172.30.20.(11+IDX)`, puerto 30303 para todos, RPC en `0.0.0.0:8545` dentro del contenedor |
| Ficheros | `static-nodes-local.json`, `permissions-local.toml` → `run-local/` | `static-nodes-docker.json`, `permissions-docker.toml` → `run-docker/` (el volumen `./:/network` los comparte con el host) |
| Bootnode | `BOOTNODE_LOCAL` (`@127.0.0.1:30303`) | `BOOTNODE_DOCKER` (`@172.30.20.11:30303`) |
| Clientes | `127.0.0.1:8545` | igual: el compose publica `127.0.0.1:8545 → rpcnode:8545`. Otro contenedor en la misma red usaría `http://rpcnode:8545` (por eso `--host-allowlist` incluye el nombre del nodo) |
| Logs | `data/run-local/<nodo>.log` | `docker compose logs -f <nodo>` |
| Parada | `local.sh stop`: SIGTERM nodo a nodo | `docker compose down`: SIGTERM al proceso 1 de cada contenedor (Besu, gracias al `exec`) y SIGKILL a los 10 s si no ha terminado; Besu necesita ~2,5 s |
| Caída de un nodo | se queda caído | `restart: unless-stopped`: Docker lo vuelve a arrancar |

---

## Anexo A · Todos los ficheros: quién los lee y quién los escribe

| Fichero | Escribe | Lee | Fase |
|---|---|---|---|
| `package.json` | tú | npm | 1, 7-11 |
| `network/qbftConfigFile.json` | tú | `generate.sh` | 0 |
| `network/generate.sh` | tú | (se ejecuta) | 0 |
| `network/local.sh` | tú | (se ejecuta) | 1, 6, 11 |
| `network/besu-node.sh` | tú | (se ejecuta; `local.sh` o Docker) | 2 |
| `network/docker-compose.yml` | tú | Docker | 12 |
| `data/genesis.json` | `generate.sh` | Besu (5 nodos) | 3 |
| `data/network.env` | `generate.sh` | `besu-node.sh` (`source`), `qbft.sh` (si lo cargas tú) | 2 |
| `data/accounts/*.key` | `generate.sh` | `hardhat.config.js`, la API (`PLATFORM_PRIVATE_KEY`) | 7-10 |
| `data/validatorN/key`, `rpcnode/key` | `generate.sh` | Besu (`--node-private-key-file`) | 3 |
| `data/static-nodes-local.json` | `generate.sh` | Besu | 3-4 |
| `data/permissions-local.toml` | `generate.sh` | `besu-node.sh` (lo copia) | 2 |
| `data/run-local/<nodo>/permissions.toml` | `besu-node.sh` (1.ª vez), Besu (API `perm_*`) | Besu | 4, 7, 9 |
| `data/run-local/<nodo>/db/` | Besu | Besu | 3-11 |
| `data/run-local/<nodo>/db/besu.ports`, `besu.networks` | Besu al arrancar, **borrados** al parar | tú (diagnóstico) | 3, 11 |
| `data/run-local/<nodo>.pid` | `local.sh` (línea 31), **borrado** en la 42 | `local.sh` (`pid_of`) | 1, 6, 11 |
| `data/run-local/<nodo>.log` | Besu (salida redirigida por `local.sh`) | tú, `local.sh logs` | 3-11 |
| `hardhat.config.js` | tú | Hardhat | 7-9 |
| `artifacts/…/EcoChainRegistry.json` | `npm run compile` | Hardhat (fases 8-9) | 8-9 |
| `abi/EcoChainRegistry.json` | (copia del artifact) | la API | 10 |
| `test-vectors/vectors.json` | `npm run vector` | `deploy.js`, `interact.js` | 8-9 |
| `deployments/ecochain.json` | `deploy.js` | `interact.js`, la API | 8-10 |

---

## Anexo B · Cómo repetir esta traza tú mismo

```bash
cd pt5-blockchain
npm run network:start

# Terminal 2: el proxy que registra el tráfico
node tools/rpc-proxy.js /tmp/rpc.jsonl

# Terminal 1: los clientes, pasando por el proxy (puerto 8555)
export ECOCHAIN_RPC_URL=http://127.0.0.1:8555
npm run network:check
npm run interact:ecochain          # si ya está hecho, solo verás las lecturas

# La API (Python)
python3 -m venv .venv && .venv/bin/pip install web3
RPC_URL=http://127.0.0.1:8555 CHAIN_ID=202611 \
CONTRACT_ADDRESS=$(jq -r .address deployments/ecochain.json) \
PLATFORM_PRIVATE_KEY=$(cat network/data/accounts/platform.key) \
ABI_PATH=abi/EcoChainRegistry.json .venv/bin/python tools/api_demo.py

# Ver las llamadas
jq -c '{m: .req.method, r: (.res.result // .res.error)}' /tmp/rpc.jsonl

# Logs de los nodos sin colores
sed 's/\x1b\[[0-9;]*m//g' network/data/run-local/validator1.log | less

# ¿Quién produjo cada bloque?
grep -h Produced network/data/run-local/validator*.log | sed 's/\x1b\[[0-9;]*m//g' | cut -c1-120

npm run network:stop
```

Para ver el comando de Besu que monta `besu-node.sh` sin arrancar nada:
`BESU=echo network/besu-node.sh validator2 local`.

Para descodificar una transacción del registro, en `node` dentro de `pt5-blockchain/`:
`require("ethers").Transaction.from("0xf8c8…")`.

---

## Anexo C · Fallos encontrados al hacer esta traza

Al reanudar una cadena guardada salieron dos fallos en `network/local.sh`. Ya están corregidos:

1. **`wait_for_blocks` daba la red por buena demasiado pronto.** Antes comprobaba
   `bloque > 1`. Con una cadena en disco, el rpcnode responde enseguida con el último bloque
   guardado (248), **antes** de que los validadores alcancen el quórum, así que `start` decía «ok»
   sin que la red estuviera produciendo. **Ahora (líneas 63-79)** guarda el primer número que ve y
   espera a uno **mayor**.
2. **`status` cortaba la tabla sin avisar.** Si un nodo tenía el proceso vivo pero aún no había
   abierto el RPC, `curl` fallaba. Con `set -euo pipefail` el script terminaba en silencio y solo se
   veía la cabecera. **Ahora (líneas 52-55)** las dos consultas llevan `|| true` y el nodo aparece
   como `activo` con `-` en bloque y peers.

En una red recién generada (bloque 0) ninguno de los dos se notaba. Por eso no salieron en las
pruebas iniciales.
