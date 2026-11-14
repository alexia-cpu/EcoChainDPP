# Guía completa de la red privada EcoChain (Besu + QBFT)

> **Objetivo de esta guía:** que al terminarla entiendas cada pieza de la red privada de PT5 (qué
> fichero hay, qué hace, por qué es necesario y cómo se conecta con lo demás) y que seas capaz de
> **reconstruirla desde una carpeta vacía**.
>
> - [RED_PRIVADA.md](RED_PRIVADA.md) es el *reporte* (qué se hizo y qué se comprobó).
> - [network/README.md](network/README.md) es la *chuleta* de comandos.
> - [RECORRIDO_RED.md](RECORRIDO_RED.md) es la *traza real* del encendido al apagado, fichero a fichero.
> - Esta guía es el *manual de aprendizaje*: va de los conceptos al detalle y acaba con una práctica
>   para replicarlo todo y preguntas para comprobar que lo has entendido.
>
> Los diagramas están en Mermaid. Se ven en GitHub y en VS Code con la extensión
> *Markdown Preview Mermaid Support*.

---

## Índice

1. [Los conceptos mínimos](#1-los-conceptos-mínimos)
2. [El mapa completo](#2-el-mapa-completo)
3. [Identidades: claves, direcciones y enodes](#3-identidades-claves-direcciones-y-enodes)
4. [El genesis: el bloque 0](#4-el-genesis-el-bloque-0)
5. [Fichero por fichero](#5-fichero-por-fichero)
6. [Cómo se conectan los nodos (P2P)](#6-cómo-se-conectan-los-nodos-p2p)
7. [Permisos: quién entra y quién escribe](#7-permisos-quién-entra-y-quién-escribe)
8. [QBFT: cómo se decide cada bloque](#8-qbft-cómo-se-decide-cada-bloque)
9. [Recorrido completo de una transacción](#9-recorrido-completo-de-una-transacción)
10. [Puertos y APIs](#10-puertos-y-apis)
11. [Hardhat sobre la red privada](#11-hardhat-sobre-la-red-privada)
12. [Práctica: replicarlo desde cero](#12-práctica-replicarlo-desde-cero)
13. [Diagnóstico de problemas](#13-diagnóstico-de-problemas)
14. [Autoevaluación](#14-autoevaluación)
15. [Glosario](#15-glosario)

---

## 1. Los conceptos mínimos

Antes de tocar ficheros hay que tener claras ocho ideas. Todo lo demás se construye sobre ellas.

| Concepto | Qué es | En nuestra red |
|---|---|---|
| **Blockchain** | Una lista de bloques donde cada bloque guarda el *hash* del anterior. Cambiar un bloque antiguo cambia su hash y rompe todos los siguientes, así que el historial no se puede modificar sin que se note. | Un bloque nuevo cada 2 s |
| **Nodo** | Un programa que guarda una copia de la cadena, ejecuta los bloques y habla con otros nodos. | 5 procesos de **Besu** |
| **Estado** | El resultado de ejecutar todos los bloques: saldos, código de los contratos y sus variables. Cada nodo lo calcula por su cuenta y todos llegan al mismo resultado. | Saldo de ECO de cada ciudadano, etc. |
| **Cuenta** | Una pareja de claves (privada/pública). La **dirección** (`0x…`, 20 bytes) sale de la pública. Quien tiene la privada puede firmar transacciones en nombre de esa dirección. | `admin` y `platform` |
| **Transacción** | Un mensaje firmado del tipo «yo, la cuenta X, quiero llamar a la función F del contrato C con estos argumentos». | `recordRecycling(...)` |
| **EVM** | La máquina virtual que ejecuta los contratos. Es igual en todos los nodos: misma entrada, mismo resultado. | La de Ethereum (fork *Cancun*) |
| **Gas** | Una medida del trabajo que cuesta una transacción. En Ethereum se paga; en nuestra red **cuesta 0**. | `gasPrice = 0` |
| **Consenso** | Las reglas para que todos los nodos acepten **el mismo** bloque siguiente. | **QBFT**: votan 4 validadores |

**La idea clave:** una blockchain es una base de datos *replicada* donde nadie puede reescribir el
pasado, y donde las escrituras (transacciones) tienen que estar **firmadas** y **aceptadas por
consenso**.

### Pública frente a privada

```mermaid
flowchart LR
  subgraph PUB["Red pública (Ethereum / Sepolia)"]
    direction TB
    P1["Cualquiera puede<br/>montar un nodo"] --> P2["Cualquiera puede<br/>enviar transacciones"]
    P2 --> P3["Consenso: Proof of Stake<br/>(miles de validadores)"]
    P3 --> P4["Gas de pago<br/>~12 s por bloque"]
  end
  subgraph PRIV["Nuestra red privada (EcoChain)"]
    direction TB
    Q1["Solo nuestros 5 nodos<br/>(nodes-allowlist)"] --> Q2["Solo admin y platform<br/>(accounts-allowlist)"]
    Q2 --> Q3["Consenso: QBFT<br/>(4 validadores conocidos)"]
    Q3 --> Q4["Gas gratis<br/>2 s por bloque, finalidad inmediata"]
  end
```

Es una **red con permisos** (*permissioned*): los participantes se conocen de antemano. Es el
modelo que usan los consorcios de empresas, y es el que encaja con EcoChain: la plataforma emite
las recompensas y unas pocas organizaciones de confianza validan.

### ¿Y Hardhat?

Antes, Hardhat hacía dos cosas: era la **herramienta** (compilar, testear, desplegar) y la
**red** (`npx hardhat node`: un solo proceso que simula una blockchain en memoria). Ahora la
**red** es la nuestra, y **Hardhat sigue siendo la herramienta**, que se conecta a ella como
cualquier cliente.

```mermaid
flowchart LR
  subgraph ANTES
    H1["Hardhat (herramienta)"] --> H2["hardhat node<br/>1 proceso, en memoria,<br/>sin consenso"]
  end
  subgraph AHORA
    H3["Hardhat (herramienta)"] -->|JSON-RPC :8545| B["Red EcoChain<br/>5 nodos Besu, QBFT,<br/>permisos, persistente"]
  end
```

---

## 2. El mapa completo

### 2.1 Los componentes en ejecución

```mermaid
flowchart TB
  subgraph CLIENTES["Clientes (fuera de la red)"]
    HH["Hardhat<br/>deploy.js · interact.js · check-network.js"]
    API["API PT2 (futuro)<br/>BlockchainGateway"]
    OPS["qbft.sh<br/>(administración)"]
  end

  subgraph RED["Red privada EcoChain · chainId 202611"]
    RPC["rpcnode<br/>NO valida<br/>RPC :8545"]
    V1["validator1<br/>(bootnode)<br/>RPC :8546"]
    V2["validator2<br/>RPC :8547"]
    V3["validator3<br/>RPC :8548"]
    V4["validator4<br/>RPC :8549"]

    RPC <--> V1 & V2 & V3 & V4
    V1 <--> V2 & V3 & V4
    V2 <--> V3 & V4
    V3 <--> V4
  end

  HH -->|"JSON-RPC (HTTP)"| RPC
  API -->|"JSON-RPC (HTTP)"| RPC
  OPS -->|"qbft_* (votos)"| V1 & V2 & V3 & V4
  OPS -->|"qbft_getValidators"| RPC
```

- Las **líneas entre nodos** son conexiones P2P (protocolo *devp2p*, puertos 30303…). Por ellas
  viajan bloques, transacciones y mensajes de consenso. Es una **malla completa**: cada nodo
  conecta con los otros 4.
- Las **flechas desde los clientes** son JSON-RPC sobre HTTP: peticiones como «¿qué bloque
  vamos?» o «envía esta transacción firmada».
- Los clientes normales **solo hablan con `rpcnode`**. Los validadores se dedican a producir
  bloques; sus puertos RPC son para administrarlos (votar validadores).

### 2.2 Los ficheros y quién usa a quién

```mermaid
flowchart LR
  subgraph FUENTE["Versionado en Git (network/)"]
    CFG["qbftConfigFile.json<br/>plantilla del genesis"]
    GEN["generate.sh"]
    NODE["besu-node.sh<br/>(config. de UN nodo)"]
    LOCAL["local.sh"]
    DC["docker-compose.yml"]
    QB["qbft.sh"]
  end

  subgraph DATA["network/data/ (generado, SECRETO, no se versiona)"]
    G["genesis.json"]
    ENV["network.env"]
    ACC["accounts/<br/>admin.key · platform.key"]
    KEYS["validator1..4/ · rpcnode/<br/>key · key.pub · address"]
    PERM["permissions-local.toml<br/>permissions-docker.toml"]
    SN["static-nodes-local.json<br/>static-nodes-docker.json"]
    RUNL["run-local/‹nodo›/<br/>db/ · permissions.toml · .log · .pid"]
    RUND["run-docker/‹nodo›/<br/>db/ · permissions.toml"]
  end

  subgraph PT5["pt5-blockchain/"]
    HC["hardhat.config.js"]
    DEP["scripts/deploy.js"]
    INT["scripts/interact.js"]
    CHK["scripts/check-network.js"]
    DJ["deployments/ecochain.json"]
  end

  CFG --> GEN
  GEN --> G & ENV & ACC & KEYS & PERM & SN
  LOCAL -->|"lanza 5 veces"| NODE
  DC -->|"entrypoint de 5 contenedores"| NODE
  NODE -->|lee| G & ENV & KEYS & PERM & SN
  NODE -->|escribe| RUNL & RUND
  HC -->|"lee claves"| ACC
  DEP --> DJ
  INT -->|"lee dirección"| DJ
  DEP & INT & CHK -.->|"usan red 'ecochain' de"| HC
```

**La regla de oro del diseño:** hay **una sola configuración de nodo** (`besu-node.sh`). El modo
local y el modo Docker solo cambian *dónde* se ejecuta (procesos en tu máquina o contenedores) y
qué direcciones IP y puertos se usan. Así no pueden divergir.

### 2.3 El ciclo de vida

```mermaid
sequenceDiagram
  autonumber
  actor Tú
  participant G as generate.sh
  participant L as local.sh / docker compose
  participant N as 5 nodos Besu
  participant H as Hardhat

  Tú->>G: npm run network:generate (UNA vez)
  G-->>Tú: data/: claves, genesis, permisos, static-nodes, network.env
  Tú->>L: npm run network:start
  L->>N: arranca validator1..4 y rpcnode (besu-node.sh)
  N->>N: se conectan en malla, los validadores empiezan a producir bloques
  L-->>Tú: "ok (bloque N)" + tabla de estado
  Tú->>H: npm run network:check
  H->>N: chainId, validadores, ritmo de bloques, prueba de cuenta no autorizada
  Tú->>H: npm run deploy:ecochain
  H->>N: tx de despliegue (firmada por admin) + setIssuer
  H-->>Tú: deployments/ecochain.json
  Tú->>H: npm run interact:ecochain
  H->>N: anchorDppSigned + recordRecycling (firmadas por platform)
  H-->>Tú: saldo del ciudadano = 10 ECO
  Tú->>L: npm run network:stop (la cadena se conserva en disco)
```

---

## 3. Identidades: claves, direcciones y enodes

Es lo que más confunde al principio. En la red hay **dos tipos de identidad**, pero **las dos se
construyen exactamente igual**: una clave privada de la curva elíptica **secp256k1**.

```mermaid
flowchart LR
  PRIV["Clave privada<br/>32 bytes aleatorios<br/>(openssl rand -hex 32)"]
  PUB["Clave pública<br/>64 bytes<br/>(punto de la curva)"]
  ADDR["Dirección<br/>20 bytes = últimos 20 de<br/>keccak256(pública)"]
  ENODE["enode<br/>enode://‹pública›@‹ip›:‹puerto›"]

  PRIV -->|"multiplicación en la curva<br/>(irreversible)"| PUB
  PUB -->|keccak256| ADDR
  PUB -->|"+ IP y puerto P2P"| ENODE
```

| | **Clave de nodo** | **Clave de cuenta** |
|---|---|---|
| Ficheros | `data/validatorN/key`, `data/rpcnode/key` | `data/accounts/admin.key`, `platform.key` |
| La usa | **Besu** (`--node-private-key-file`) | **Hardhat** / la API (firma transacciones) |
| Sirve para | identificarse en P2P (cifrar y autenticar conexiones) y, en los validadores, **firmar los mensajes de consenso y los bloques** | **firmar transacciones** |
| Su pública aparece en | el **enode** → `nodes-allowlist` y `static-nodes` | — |
| Su dirección aparece en | `extraData` del genesis (lista de validadores) y en `miner` de cada bloque | `alloc` del genesis (saldo) y `accounts-allowlist` |

> **Por qué importa:** si un validador pierde su `key`, no puede seguir votando bloques (su
> dirección está en la lista de validadores, pero ya no puede firmar). Si alguien roba
> `platform.key`, puede acuñar ECO, porque esa cuenta tiene `RELAYER_ROLE` en el contrato y está en
> la allowlist. Por eso `data/` es **secreto** y está en `.gitignore`, y las claves tienen permisos
> `600`.

Ejemplo real de tu `data/`:

```text
data/validator1/key       0x…(privada, no se enseña)
data/validator1/key.pub   0xf508e017da6c…            ← 64 bytes
data/validator1/address   0x0d8dd2cbc2bff4de…166a    ← keccak256(pub)[12:]
enode de validator1       enode://f508e017da6c…@127.0.0.1:30303
```

---

## 4. El genesis: el bloque 0

El **genesis** es el primer bloque. Lo escribimos nosotros a mano (a partir de una plantilla) y
define **las reglas de la red**. Todos los nodos tienen que arrancar con **exactamente el mismo**
`genesis.json`: si un byte cambia, el hash del bloque 0 es otro y los nodos se consideran redes
distintas y no se hablan.

Tu `data/genesis.json` (resumido):

```jsonc
{
  "config": {
    "chainId": 202611,          // identificador de la red
    "berlinBlock": 0,           // forks de Ethereum activas desde el bloque 0...
    "londonBlock": 0,
    "shanghaiTime": 0,
    "cancunTime": 0,            // ...hasta Cancun (la EVM más reciente que usamos)
    "zeroBaseFee": true,        // la comisión base (EIP-1559) es siempre 0
    "qbft": {
      "blockperiodseconds": 2,      // un bloque cada 2 s como mínimo
      "epochlength": 30000,         // cada 30000 bloques se limpian los votos pendientes
      "requesttimeoutseconds": 4    // si una ronda no cierra en 4 s, cambio de ronda
    }
  },
  "gasLimit": "0x1fffffffffffff",   // gas máximo por bloque: enorme, sin límite práctico
  "difficulty": "0x1",               // no hay minería: valor fijo
  "mixHash": "0x6374…6365",          // "valor mágico" que marca los bloques BFT
  "alloc": {                         // saldos iniciales
    "7741e13e…664f": { "balance": "0xd3c21bcecceda1000000" },  // admin
    "05bbe2a1…8398": { "balance": "0xd3c21bcecceda1000000" }   // platform
  },
  "extraData": "0xf87aa0…c080c0"     // la lista de validadores iniciales (ver abajo)
}
```

### Campo a campo: por qué cada uno

| Campo | Por qué lo necesitamos |
|---|---|
| `chainId: 202611` | Va **dentro de cada transacción firmada** (EIP-155). Una transacción firmada para nuestra red no vale en otra y al revés (protección contra *replay*). Hardhat lo comprueba: en `hardhat.config.js` también pone `chainId: 202611`, y si no coincide se niega a enviar. Elegimos un número que no usa ninguna red pública conocida. |
| Forks a 0 | Ethereum ha cambiado la EVM con el tiempo (*hard forks*). Al activarlas todas desde el bloque 0, nuestra EVM es la moderna (Cancun) desde el principio. **Esto tiene que coincidir con `evmVersion: "cancun"` del compilador**: si compilas para una EVM más nueva que la de la red, el contrato usa instrucciones que la red no conoce y falla. |
| `zeroBaseFee` | Desde London, cada bloque tiene una comisión base. Con esto vale siempre 0. Junto con `--min-gas-price=0` en los nodos y `gasPrice: 0` en Hardhat, el gas sale gratis. |
| `qbft.blockperiodseconds` | Ritmo de bloques. Con 2 s, una transacción se confirma en ≈2 s. |
| `qbft.requesttimeoutseconds` | Tiempo de espera de una ronda de consenso antes de rendirse y pasar a la siguiente (sección 8). |
| `qbft.epochlength` | Cada *epoch* es un punto de control: se descartan los votos de validadores que no hayan prosperado. |
| `gasLimit` | Gas máximo por bloque. Con gas gratis no hay motivo para limitarlo. |
| `difficulty`, `nonce` | Son de la minería (Proof of Work). En QBFT no se usan, pero el formato de bloque los exige. |
| `mixHash` | En hexadecimal es el texto ASCII `"ctical byzantine fault tolerance"`. Es el identificador que exige Besu en los bloques IBFT2/QBFT. Se copia tal cual. |
| `alloc` | Saldo inicial de ETH de la red (no de ECO). Con gas gratis no haría falta, pero evita errores si alguna herramienta calcula una comisión distinta de 0. `0xd3c21bcecceda1000000` = 10²⁴ wei = 1.000.000 «ETH». |
| `extraData` | Ver abajo. Es el campo **más importante** en QBFT. |

### `extraData`: la lista de validadores

En QBFT, `extraData` es una estructura codificada en **RLP** (el formato binario de Ethereum):

```text
0xf87a                                   ← lista RLP de 122 bytes con 5 elementos:
  a0 0000…0000                           1. "vanity": 32 bytes a cero (libres)
  f854                                   2. lista de validadores (84 bytes = 4 × 21):
     94 b2eb85928a93dbb35414c100532b1fc43bb81eef     ← validator4
     94 5e59b1be4b17c58b1791612d8dc905e71afd9c66     ← validator2
     94 0d8dd2cbc2bff4de6dba7ff49074b79ccd4f166a     ← validator1
     94 6c283c00d4880d298d43727bbf08dc49bac0b44c     ← validator3
  c0                                     3. voto: ninguno (lista vacía)
  80                                     4. ronda: 0
  c0                                     5. sellos (commit seals): ninguno en el genesis
```

`0x94` significa «a continuación vienen 20 bytes» (0x80 + 20). **No se escribe a mano**: lo genera
`besu operator generate-blockchain-config` a partir de las claves que crea. En cada bloque nuevo, el
campo 5 lleva las **firmas de los validadores que lo aprobaron**; así cualquiera puede verificar que
un bloque fue aceptado por la mayoría.

---

## 5. Fichero por fichero

### 5.1 `network/qbftConfigFile.json`: la plantilla

```json
{
  "genesis": { …todo lo de la sección 4 salvo alloc y extraData… },
  "blockchain": { "nodes": { "generate": true, "count": 4 } }
}
```

Es la **entrada** de `besu operator generate-blockchain-config`. La parte `genesis` se copia al
genesis final. La parte `blockchain.nodes` le dice a Besu: «genera **4** parejas de claves y
pon sus direcciones como validadores en `extraData`».

- **Para qué es importante:** es la única fuente de las reglas de la red (chainId, forks, tiempos).
  Si quieres cambiar el ritmo de bloques o el número de validadores iniciales, se cambia aquí y se
  regenera.
- **Se conecta con:** `generate.sh` (la lee); `hardhat.config.js` repite el `chainId` y el
  `evmVersion` debe cuadrar con las forks.

### 5.2 `network/generate.sh`: crea toda la red

Se ejecuta **una vez**. Genera `data/` y se niega a sobrescribirlo (perderías las claves y la
cadena) salvo con `--force`.

```mermaid
flowchart TB
  S0["¿Existe data/?"] -->|"sí, sin --force"| X["error: no pisa claves"]
  S0 -->|"no (o --force: rm -rf data)"| S1
  S1["1 · Cuentas<br/>openssl rand → accounts/admin.key, platform.key<br/>besu public-key export-address → *.address"]
  S2["2 · Plantilla con saldos<br/>jq: qbftConfigFile.json + alloc{admin, platform}<br/>→ data/qbftConfigFile.json (temporal)"]
  S3["3 · Genesis + validadores<br/>besu operator generate-blockchain-config<br/>→ networkFiles/genesis.json + keys/‹dirección›/key.priv, key.pub"]
  S4["4 · Renombrar<br/>keys/‹dirección›/ (orden alfabético) → validator1..4/{key, key.pub, address}<br/>borrar networkFiles/ y la plantilla temporal"]
  S5["5 · Nodo RPC<br/>openssl rand → rpcnode/key<br/>besu public-key export → rpcnode/key.pub"]
  S6["6 · Para local y docker:<br/>permissions-‹modo›.toml (5 enodes + 2 cuentas)<br/>static-nodes-‹modo›.json (5 enodes)"]
  S7["7 · network.env<br/>CHAIN_ID, direcciones, BOOTNODE_LOCAL/DOCKER"]
  S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
```

Detalles que conviene entender:

- **Función `besu()`**: usa `$BESU` si está definido, si no `besu` del PATH, y si no la imagen de
  Docker. Así el script funciona en máquinas con o sin Besu instalado.
- **`new_key()`**: una clave privada secp256k1 son 32 bytes aleatorios. En teoría el valor debe
  ser menor que el orden de la curva *n*, pero la probabilidad de pasarse es ~2⁻¹²⁸ (nunca pasa).
  Se guarda con `chmod 600`, para que solo tu usuario pueda leerla.
- **¿Por qué el nodo RPC no lo genera Besu?** Porque `generate-blockchain-config` solo crea claves
  de **validadores** (las mete en `extraData`). El nodo RPC necesita una identidad P2P pero **no**
  debe ser validador, así que su clave se crea aparte.
- **¿Por qué dos versiones (local y docker)?** El enode incluye IP y puerto, y estos cambian según
  el modo:

  | Modo | IP de cada nodo | Puerto P2P |
  |---|---|---|
  | local | `127.0.0.1` (todos) | `30303 + i` → 30303…30307 (deben ser distintos) |
  | docker | `172.30.20.11` … `.15` (una IP por contenedor) | `30303` (todos; cada uno tiene su IP) |

  donde `i` = 0 (validator1) … 3 (validator4), 4 (rpcnode).

- **`network.env`**: un fichero `CLAVE=valor` que leen los demás scripts con `source`. Así nadie
  tiene que copiar direcciones a mano.

### 5.3 Lo que hay en `network/data/`

```text
data/
├── genesis.json                 reglas de la red + validadores iniciales     → todos los nodos
├── network.env                  direcciones y bootnodes                      → besu-node.sh, tú
├── accounts/
│   ├── admin.key / .address     cuenta que despliega y administra el contrato → Hardhat [0]
│   └── platform.key / .address  cuenta de la API (envía las transacciones)    → Hardhat [1]
├── validator1/ … validator4/
│   ├── key                      clave privada del nodo (P2P + firma de bloques)
│   ├── key.pub                  su clave pública (va en el enode)
│   └── address                  su dirección (va en extraData)
├── rpcnode/
│   ├── key                      clave privada del nodo RPC (solo P2P)
│   └── key.pub
├── permissions-local.toml       allowlists con enodes 127.0.0.1               → plantilla
├── permissions-docker.toml      allowlists con enodes 172.30.20.x             → plantilla
├── static-nodes-local.json      los 5 enodes (malla completa), modo local
├── static-nodes-docker.json     los 5 enodes, modo Docker
├── run-local/                   ESTADO de ejecución del modo local
│   ├── validator1.log / .pid    log y PID de cada proceso (los crea local.sh)
│   └── validator1/
│       ├── db/                  la base de datos de la cadena (RocksDB) de ese nodo
│       └── permissions.toml     copia propia de los permisos de ese nodo
└── run-docker/                  igual, para el modo Docker
```

**Separación importante:** lo de arriba (claves, genesis, permisos) es la **definición** de la
red; `run-*/` es el **estado** (la cadena acumulada). Por eso `local.sh reset` borra solo
`run-local/` (la cadena vuelve a empezar desde el bloque 0) y mantiene las claves.

### 5.4 `network/besu-node.sh`: la configuración de UN nodo

Es el corazón. Recibe `<nodo> <modo>` y arranca Besu con todos sus parámetros. `local.sh` lo llama
5 veces y Docker lo usa como `entrypoint` de los 5 contenedores.

```mermaid
flowchart LR
  IN["besu-node.sh validator2 local"] --> IDX["IDX = 1<br/>(validator1=0 … rpcnode=4)"]
  IDX --> RUN["RUN = data/run-local/validator2<br/>copia permissions-local.toml si no existe"]
  RUN --> MODE{"modo"}
  MODE -->|local| L["P2P 127.0.0.1:30304<br/>RPC 127.0.0.1:8547<br/>métricas :9546"]
  MODE -->|docker| D["P2P 172.30.20.12:30303<br/>RPC 0.0.0.0:8545<br/>métricas :9545"]
  L & D --> API{"¿rpcnode?"}
  API -->|sí| A1["APIs: ETH,NET,WEB3,QBFT,TXPOOL"]
  API -->|no| A2["+ ADMIN, PERM"]
  A1 & A2 --> EXEC["exec besu …flags…"]
```

Cada parámetro, uno por uno:

| Parámetro | Qué hace | Por qué |
|---|---|---|
| `--genesis-file=data/genesis.json` | Reglas y bloque 0 | Todos con el mismo genesis = misma red |
| `--node-private-key-file=data/<nodo>/key` | Identidad del nodo | Sin esto Besu crearía una clave aleatoria, el enode no coincidiría con la allowlist y el validador no podría firmar como tal |
| `--data-path=$RUN/db` | Dónde guarda la cadena | Separado por nodo **y por modo** |
| `--sync-mode=FULL` | Ejecuta todos los bloques desde el genesis | El modo por defecto (SNAP) descarga el estado de otros nodos; en una red nueva y pequeña no tiene sentido |
| `--p2p-host` / `--p2p-port` | Dirección P2P anunciada | Debe coincidir **exactamente** con su enode en la allowlist |
| `--static-nodes-file` | Lista de nodos a los que conectarse siempre | Malla completa sin depender del descubrimiento (sección 6) |
| `--discovery-mode=V4` | Protocolo de descubrimiento clásico | El que usan los enodes y bootnodes |
| `--bootnodes=<enode de validator1>` | Nodo al que preguntar por otros | Todos menos validator1 (que es el bootnode) |
| `--min-gas-price=0` | Acepta transacciones con gas a 0 | Sin esto, el nodo rechaza las transacciones gratis |
| `--permissions-nodes-config-file-enabled` + `…-file` | Solo conecta con enodes de la lista | Red cerrada a nuestros nodos |
| `--permissions-accounts-config-file-enabled` + `…-file` | Solo acepta transacciones de esas cuentas | Solo admin y platform escriben |
| `--rpc-http-enabled`, `-host`, `-port`, `-api` | Activa JSON-RPC por HTTP | Es por donde entran Hardhat y la API |
| `--host-allowlist=localhost,127.0.0.1,<nodo>` | Cabeceras `Host` aceptadas | Protege contra *DNS rebinding* (una web maliciosa que intenta hablar con tu nodo local). Incluye el nombre del servicio para Docker |
| `--metrics-enabled`, `-host`, `-port` | Métricas Prometheus | Para el futuro Grafana |

Dos decisiones que vienen de errores reales (sección 13):

1. **`RUN=data/run-$MODE/$NODE`**: al principio era `data/run/$NODE`, compartido por los dos
   modos. Como la copia de `permissions.toml` solo se hace si no existe, Docker habría heredado la
   de local, con enodes `127.0.0.1`, y los nodos no se habrían aceptado entre sí.
2. **Copia propia de `permissions.toml` por nodo**: Besu **reescribe** ese fichero si cambias las
   listas por API (`perm_addNodesToAllowlist`…). Si 5 procesos escribieran el mismo fichero, se
   pisarían.

El script acaba con `exec "$BESU" "${ARGS[@]}"`: `exec` **sustituye** el proceso del script por
Besu (mismo PID). Así `local.sh` puede matar el PID guardado, y en Docker Besu recibe directamente
las señales de parada.

### 5.5 `network/local.sh`: los 5 nodos como procesos

| Subcomando | Qué hace |
|---|---|
| `start` | Comprueba que existe `data/genesis.json`; para cada nodo: `nohup ./besu-node.sh <nodo> local > run-local/<nodo>.log &` y guarda el PID en `<nodo>.pid`. Luego espera hasta 90 s a que el RPC informe de un bloque **nuevo** (mayor que el primero que vio: así no da por buena una cadena reanudada antes de que haya quórum) y muestra el estado. |
| `stop` | `kill` a cada PID y espera hasta 15 s a que termine. La cadena queda en disco. |
| `status` | Para cada nodo: ¿el PID sigue vivo? Si lo está, pregunta `eth_blockNumber` y `net_peerCount` por su puerto RPC. |
| `logs <nodo>` | `tail -f` de su log. |
| `stop-node` / `start-node <nodo>` | Parar o arrancar uno solo (demo de tolerancia a fallos). |
| `reset` | `stop` y borra `run-local/` (cadena desde 0; claves intactas). |

La función `rpc()` es la forma más simple de hablar JSON-RPC:

```bash
curl -s -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}' http://127.0.0.1:8545
# → {"jsonrpc":"2.0","id":1,"result":"0x3f"}     (0x3f = bloque 63)
```

Es exactamente lo que hacen Hardhat, ethers.js o la API por debajo.

### 5.6 `network/docker-compose.yml`: los 5 nodos en contenedores

```mermaid
flowchart TB
  subgraph HOST["Tu máquina (host)"]
    P1["127.0.0.1:8545"] --> R
    P2["127.0.0.1:8546…8549"] --> V
    subgraph NET["Red Docker 'ecochain' · 172.30.20.0/24"]
      V["validator1 .11 · validator2 .12<br/>validator3 .13 · validator4 .14<br/>(cada uno :8545 RPC, :30303 P2P)"]
      R["rpcnode .15<br/>:8545 RPC, :30303 P2P"]
      V <-->|"P2P :30303 (solo dentro)"| R
    end
    VOL["./ (network/) montado en /network<br/>en TODOS los contenedores"]
  end
  VOL -.-> V & R
```

- **`x-besu-node: &besu-node`** es un *ancla* YAML: define la parte común una vez, y cada servicio
  la hereda con `<<: *besu-node`.
- **`image: hyperledger/besu:26.10.2`**: versión fija, para que todos usen la misma.
- **`entrypoint: ["/bin/bash", "/network/besu-node.sh"]`** + **`command: ["validator2", "docker"]`**:
  el contenedor ejecuta `besu-node.sh validator2 docker`, el mismo script que en local.
- **`volumes: ./:/network`**: el contenedor ve la carpeta `network/` (scripts y `data/`). La cadena
  se escribe en `data/run-docker/`, en tu disco, y sobrevive a `docker compose down`.
- **`user: "${HOST_UID}:${HOST_GID}"`**: el proceso corre con tu usuario, así los ficheros que crea en
  `data/` son tuyos y puede leer las claves (`chmod 600`).
- **IPs fijas** (`ipv4_address`): necesarias porque los enodes de `permissions-docker.toml` y
  `static-nodes-docker.json` llevan la IP.
- **Puertos publicados solo en `127.0.0.1`**: nadie desde fuera de tu máquina puede llegar al RPC.
  Se publican con los **mismos números que en local**, así Hardhat y `qbft.sh` funcionan igual en
  los dos modos. El P2P no se publica: los nodos se hablan dentro de la red de Docker.
- **`restart: unless-stopped`**: si un nodo se cae, Docker lo reinicia.

> ⚠️ El modo Docker está validado en sintaxis y argumentos, pero **no se ha ejecutado** (no había
> Docker en la máquina). La primera vez, comprueba con `npm run network:check`.

### 5.7 `network/qbft.sh`: gobierno de validadores

| Subcomando | Método JSON-RPC | A qué nodos |
|---|---|---|
| `validators` | `qbft_getValidatorsByBlockNumber ["latest"]` | rpcnode (8545) |
| `vote add\|remove <dir>` | `qbft_proposeValidatorVote [dir, true\|false]` | los 4 validadores (8546-8549) |
| `pending` | `qbft_getPendingVotes` | los 4 validadores |
| `discard <dir>` | `qbft_discardValidatorVote [dir]` | los 4 validadores |

Cómo funciona una votación se explica en la sección 8.4.

### 5.8 Los ficheros de Hardhat (pt5-blockchain/)

| Fichero | Qué hace | Se conecta con |
|---|---|---|
| `hardhat.config.js` | Define la red `ecochain`: URL `ECOCHAIN_RPC_URL` o `http://127.0.0.1:8545`, `chainId: 202611`, `gasPrice: 0` y dos cuentas: `[0]` admin y `[1]` platform. Las claves salen de las variables de entorno `ECOCHAIN_ADMIN_KEY`/`ECOCHAIN_PLATFORM_KEY` o, si no están, de `network/data/accounts/*.key`. Compila con `evmVersion: "cancun"`. | `data/accounts/`, nodo RPC |
| `scripts/deploy.js` | Con **admin** despliega `EcoChainRegistry(platform, "PLATFORM")`. El constructor da a admin `DEFAULT_ADMIN_ROLE` y a platform `RELAYER_ROLE`. Después llama a `setIssuer(emisor de demo)` y guarda `deployments/ecochain.json` (dirección, tx, bloque, cuentas). | contrato, `deployments/` |
| `scripts/interact.js` | Con **platform**: si el DPP de ejemplo no está anclado, `anchorDppSigned` (el contrato verifica la firma ES256K con `ecrecover`); si el envase no se ha reciclado, `recordRecycling(dppKey, ciudadano, 10)`, que acuña 10 ECO. Es **idempotente**: se puede repetir sin duplicar nada. | `deployments/ecochain.json`, `test-vectors/vectors.json` |
| `scripts/check-network.js` | Prueba de salud: chainId, validadores y cuántos caídos tolera, peers, ritmo de bloques en 6 s, proponente del último bloque, saldos, y que una cuenta **aleatoria** no puede enviar transacciones. | nodo RPC |
| `package.json` | Atajos `npm run network:*`, `deploy:ecochain`, `interact:ecochain`. | todo |

> `deployments/localhost.json` es un resto de la red Hardhat antigua; ya no lo usa nada y se puede
> borrar.

---

## 6. Cómo se conectan los nodos (P2P)

Un nodo Besu que arranca está solo. Para encontrar a los demás tiene **tres mecanismos**, y los
usamos todos:

```mermaid
sequenceDiagram
  participant V2 as validator2 (arrancando)
  participant V1 as validator1 (bootnode)
  participant V3 as validator3

  Note over V2: lee static-nodes-local.json (5 enodes)
  V2->>V1: conexión RLPx a enode://f508…@127.0.0.1:30303
  V1->>V1: ¿está el enode de V2 en mi nodes-allowlist? sí → acepto
  V1-->>V2: handshake: misma red (genesis/chainId) ✓
  V2->>V3: conexión directa (también está en static-nodes)
  V3-->>V2: aceptada
  Note over V2,V1: además, descubrimiento V4 (UDP) vía el bootnode:<br/>"¿a quién conoces?" → refuerza la malla
  Note over V2: peers = 4 → sincroniza bloques y participa en el consenso
```

1. **Static nodes** (`--static-nodes-file`): «conéctate siempre a estos y reconecta si se cae la
   conexión». Es lo que garantiza la **malla completa**.
2. **Bootnode** (`--bootnodes`): un nodo conocido al que preguntar «¿quién más hay?».
3. **Descubrimiento V4** (`--discovery-mode=V4`): el protocolo UDP con el que los nodos se pasan
   listas de vecinos.

**Por qué static nodes:** en la primera prueba solo había bootnode y validator1 se quedaba con un
único peer. En QBFT cada validador necesita recibir los mensajes de los otros para llegar al
quórum, así que conviene que todos estén conectados con todos. En una red con permisos los nodos se
conocen de antemano, y lo normal es dárselos directamente.

**Doble filtro:** aunque un nodo esté en `static-nodes`, la conexión solo se acepta si su enode está
en la `nodes-allowlist` del otro extremo. Un desconocido con la IP y el puerto correctos **no**
entra.

**Handshake:** al conectar, los nodos comparan *chainId* y *hash del genesis*. Si no coinciden, se
desconectan: son redes distintas.

---

## 7. Permisos: quién entra y quién escribe

```toml
# data/run-local/<nodo>/permissions.toml
nodes-allowlist=["enode://f508…@127.0.0.1:30303", "enode://5912…@127.0.0.1:30304", … 5 en total]
accounts-allowlist=["0x7741e13e…664f", "0x05bbe2a1…8398"]   # admin, platform
```

```mermaid
flowchart TB
  subgraph NIVEL1["Nivel 1 · Red (nodes-allowlist)"]
    A["Conexión P2P entrante"] --> B{"¿enode en la lista?"}
    B -->|no| B1["rechazada"]
    B -->|sí| B2["peer aceptado"]
  end
  subgraph NIVEL2["Nivel 2 · Cuentas (accounts-allowlist)"]
    C["Transacción firmada"] --> D{"¿remitente en la lista?"}
    D -->|no| D1["'Sender account not authorized<br/>to send transactions'"]
    D -->|sí| D2["entra en el txpool"]
  end
  subgraph NIVEL3["Nivel 3 · Contrato (AccessControl)"]
    E["Llamada a recordRecycling"] --> F{"¿msg.sender tiene RELAYER_ROLE?"}
    F -->|no| F1["revert"]
    F -->|sí| F2["acuña ECO"]
  end
  B2 --> C
  D2 --> E
```

Son **tres capas independientes**:

| Capa | Dónde se configura | Protege de |
|---|---|---|
| Nodos | `nodes-allowlist` (Besu) | nodos ajenos que intentan unirse a la red |
| Cuentas | `accounts-allowlist` (Besu) | cuentas ajenas que intentan escribir *cualquier cosa* |
| Roles | `AccessControl` (contrato) | cuentas permitidas que intentan hacer lo que no les toca |

- **Los ciudadanos no necesitan estar en la allowlist**: solo *reciben* tokens, no firman
  transacciones. La que firma es `platform`, en su nombre.
- **Es permisionado *local***: cada nodo tiene su propio fichero, y por eso todos deben tener la
  **misma** lista. La alternativa es el permisionado *on-chain* (la lista vive en un contrato), que
  es más complejo y queda como posible ampliación.

---

## 8. QBFT: cómo se decide cada bloque

**QBFT** (*Quorum Byzantine Fault Tolerance*) es un algoritmo de consenso **BFT**: funciona aunque
algunos validadores fallen, o incluso **mientan** (fallos «bizantinos»), siempre que sean menos de
un tercio.

### 8.1 Las cuentas del quórum

Con **n** validadores:

- Fallos tolerados: **f = ⌊(n−1)/3⌋**
- Quórum (votos necesarios para cerrar un bloque): **⌈2n/3⌉**

| n validadores | f tolerados | quórum | |
|---|---|---|---|
| 1 | 0 | 1 | sin tolerancia (como Hardhat) |
| 3 | 0 | 2 | ¡no tolera ninguno! |
| **4** | **1** | **3** | **nuestra red: el mínimo útil** |
| 7 | 2 | 5 | |

Por eso elegimos **4**: es el número mínimo con el que la red sigue funcionando con un validador
caído.

**¿Por qué 2/3?** Cualquier par de grupos de 3 validadores (de 4) comparte al menos 2. Así, aunque 1
mienta, siempre queda al menos 1 honesto que ha visto los dos grupos, y es imposible que se cierren
**dos bloques distintos** a la misma altura. A esa garantía se le llama **seguridad**.

### 8.2 Una ronda normal

Para cada altura (número de bloque) hay un **proponente**, elegido por turnos entre los
validadores (rotación *round-robin*):

```mermaid
sequenceDiagram
  autonumber
  participant P as Proponente (p. ej. validator2)
  participant A as validator1
  participant B as validator3
  participant C as validator4

  Note over P: pasan 2 s desde el bloque anterior (blockperiodseconds)
  P->>P: coge transacciones del txpool, las ejecuta en la EVM y arma el bloque
  P->>A: PROPOSAL (bloque)
  P->>B: PROPOSAL
  P->>C: PROPOSAL
  Note over A,C: cada uno valida el bloque: firma del proponente, que le toque a él,<br/>y que la ejecución da el mismo estado
  A->>P: PREPARE
  A->>B: PREPARE
  A->>C: PREPARE
  B->>P: PREPARE (y a todos)
  C->>P: PREPARE (y a todos)
  Note over P,C: cuando cada uno ve 3 PREPARE (quórum) → "preparado"
  P->>A: COMMIT + sello (firma del bloque)
  A->>P: COMMIT + sello (todos a todos)
  B->>P: COMMIT + sello
  C->>P: COMMIT + sello
  Note over P,C: con 3 sellos COMMIT → bloque FINAL<br/>los sellos se guardan en extraData, el rpcnode lo recibe y lo importa
```

- **Finalidad inmediata:** un bloque cerrado **nunca** se revierte. En Ethereum público hay que
  esperar unos minutos para estar seguro; aquí, en cuanto llega el recibo, es definitivo.
- El campo `miner` del bloque es la dirección del **proponente** (`check-network.js` lo enseña).
- El `rpcnode` **no** participa en las votaciones: recibe los bloques terminados, comprueba los
  sellos y los ejecuta.
- Se producen bloques aunque no haya transacciones (bloques vacíos). Así se ve que la red está viva.

### 8.3 Cuando un validador falla: cambio de ronda

```mermaid
flowchart LR
  R0["Ronda 0<br/>proponente: validator4 (CAÍDO)<br/>nadie recibe PROPOSAL"] -->|"timeout 4 s"| RC1["ROUND-CHANGE<br/>(3 validadores lo piden)"]
  RC1 --> R1["Ronda 1<br/>proponente: el siguiente<br/>bloque cerrado ✓"]
  R1x["Ronda 1 también falla"] -.->|"timeout 8 s"| R2["Ronda 2"] -.->|"timeout 16 s"| R3["Ronda 3 …"]
```

- El timeout de la ronda *r* es **4 s × 2ʳ** (`requesttimeoutseconds` = 4, y se duplica en cada
  ronda fallida).
- **Lo que mediste:**

  | Validadores activos | Bloques en 10 s | Por qué |
  |---|---|---|
  | 4/4 | 5 | uno cada 2 s |
  | 3/4 | 3 | cuando le toca proponer al caído se pierden 4 s de timeout |
  | 2/4 | 0 | 2 < quórum 3: **se para**, pero **no se corrompe** (prefiere parar a equivocarse) |
  | otra vez 3/4 | se recupera en ~35 s | los timeouts se habían ido duplicando (4+8+16…) hasta la ronda 3 |

Esto es lo que diferencia un algoritmo BFT: **ante la duda, para** (prioriza la consistencia
frente a la disponibilidad).

### 8.4 Votar validadores (gobierno)

La lista de validadores no es fija: se cambia **votando desde los propios validadores**.

```mermaid
sequenceDiagram
  actor Op as Operador (qbft.sh)
  participant V1 as validator1
  participant V2 as validator2
  participant V3 as validator3
  participant V4 as validator4

  Op->>V1: qbft_proposeValidatorVote(V4, false)
  Op->>V2: ídem
  Op->>V3: ídem
  Op->>V4: ídem
  Note over V1,V4: cada validador mete su voto en extraData<br/>de los bloques que propone
  Note over V1,V4: cuando más de la mitad (3 de 4) han votado → V4 sale<br/>ahora n=3, quórum 2
  Op->>V1: qbft_discardValidatorVote(V4)  (y en los demás)
  Note over V1,V4: el voto ya aplicado se retira: si no, seguiría pendiente<br/>y podría deshacer una decisión futura
```

- Un voto **no es inmediato**: cada validador lo incluye cuando le toca proponer. Por eso
  `sleep 10` en los ejemplos.
- **Hay que hacer `discard` tras aplicarse**: Besu mantiene el voto pendiente. Si después vuelves
  a añadir V4 y no habías retirado el voto de quitarlo, los votos antiguos chocan con la nueva
  decisión. Lo descubrimos en las pruebas (`qbft.sh pending`).
- Para añadir un validador **nuevo** de verdad (un 5.º nodo), además de votarlo hay que darle clave,
  meter su enode en la `nodes-allowlist` de todos y arrancarlo.

---

## 9. Recorrido completo de una transacción

Qué pasa exactamente al ejecutar `registry.recordRecycling(dppKey, ciudadano, 10)` en
`interact.js`:

```mermaid
sequenceDiagram
  autonumber
  participant JS as interact.js (ethers)
  participant HC as hardhat.config.js
  participant RPC as rpcnode :8545
  participant POOL as txpool (todos los nodos)
  participant PROP as Validador proponente
  participant VAL as Resto de validadores
  participant EVM as EVM + estado

  JS->>HC: signer [1] = platform (clave de data/accounts/platform.key)
  JS->>JS: codifica la llamada: selector keccak("recordRecycling(bytes32,address,uint256)")[0:4] + argumentos
  JS->>RPC: eth_getTransactionCount(platform) → nonce
  JS->>RPC: eth_estimateGas → gasLimit (~96k)
  JS->>JS: arma la tx {nonce, gasPrice 0, gasLimit, to: contrato, data, chainId 202611}<br/>y la FIRMA con la clave de platform (secp256k1)
  JS->>RPC: eth_sendRawTransaction(tx firmada)
  RPC->>RPC: recupera el remitente de la firma → ¿en accounts-allowlist? ✓<br/>¿gasPrice ≥ min-gas-price (0)? ✓  ¿nonce correcto? ✓
  RPC-->>JS: hash de la tx
  RPC->>POOL: la propaga por P2P a los validadores
  PROP->>EVM: al armar el bloque, ejecuta la tx:<br/>onlyRole(RELAYER_ROLE) ✓ · !recycled[dppKey] ✓ · _mint(ciudadano, 10)
  PROP->>VAL: PROPOSAL → PREPARE → COMMIT (sección 8.2)
  VAL->>EVM: cada nodo re-ejecuta el bloque y llega al mismo estado
  Note over RPC: el rpcnode importa el bloque final
  JS->>RPC: tx.wait(): eth_getTransactionReceipt (repite hasta que exista)
  RPC-->>JS: recibo {status 1, blockNumber 51, gasUsed 96282, logs: Transfer, Recycled}
  JS->>RPC: eth_call balanceOf(ciudadano) → 10
```

Fíjate en que:

- **La firma se hace en el cliente** (Hardhat o la API), nunca en el nodo. El nodo recibe la
  transacción ya firmada (`eth_sendRawTransaction`) y **recupera** el remitente a partir de la
  firma. Por eso no hay contraseñas: la identidad es la firma.
- **El `nonce`** es un contador por cuenta (0, 1, 2…). Impide que alguien reenvíe la misma
  transacción dos veces y fija el orden. Si la API envía muchas transacciones seguidas, tiene que
  gestionarlo (por eso la idea del *outbox worker* en AMPLIACIONES.md).
- **Leer es gratis e inmediato** (`eth_call`): no crea transacción ni bloque, solo consulta el
  estado del nodo.
- **Los eventos** (`Transfer`, `Recycled`) quedan en el recibo. Es lo que leerá un explorador o la
  API para saber qué pasó.

---

## 10. Puertos y APIs

| Nodo | JSON-RPC (host) | Métricas | P2P (modo local) | APIs |
|---|---|---|---|---|
| rpcnode | **8545** | 9549 | 30307 | ETH, NET, WEB3, QBFT, TXPOOL |
| validator1 | 8546 | 9545 | 30303 | + ADMIN, PERM |
| validator2 | 8547 | 9546 | 30304 | + ADMIN, PERM |
| validator3 | 8548 | 9547 | 30305 | + ADMIN, PERM |
| validator4 | 8549 | 9548 | 30306 | + ADMIN, PERM |

Todos escuchan solo en `127.0.0.1`.

| API | Para qué | Ejemplo |
|---|---|---|
| ETH | Bloques, saldos, enviar transacciones, llamar contratos | `eth_blockNumber`, `eth_sendRawTransaction`, `eth_call` |
| NET | Estado de la red | `net_peerCount` |
| WEB3 | Versión del cliente | `web3_clientVersion` |
| QBFT | Validadores y votos | `qbft_getValidatorsByBlockNumber`, `qbft_proposeValidatorVote` |
| TXPOOL | Transacciones pendientes | `txpool_besuTransactions` |
| ADMIN | Peers del nodo | `admin_peers`, `admin_nodeInfo` |
| PERM | Cambiar allowlists en caliente | `perm_getAccountsAllowlist`, `perm_addAccountsToAllowlist` |

**¿Por qué el rpcnode no tiene ADMIN ni PERM?** Porque es la puerta por la que entran la API y las
herramientas. Si alguien comprometiera la API, no podría cambiar los permisos ni los peers de la
red desde ahí.

Pruébalo tú mismo:

```bash
rpc() { curl -s -H 'Content-Type: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$2\",\"params\":${3:-[]}}" "http://127.0.0.1:$1" | jq; }
rpc 8545 eth_chainId                              # "0x31773" = 202611
rpc 8545 qbft_getValidatorsByBlockNumber '["latest"]'
rpc 8546 admin_peers | jq '.result[].enode'       # los 4 peers de validator1
rpc 8546 perm_getAccountsAllowlist
rpc 8545 eth_getBlockByNumber '["latest", false]' | jq '.result | {number, miner, extraData}'
```

---

## 11. Hardhat sobre la red privada

```mermaid
flowchart LR
  subgraph DEV["Desarrollo y tests"]
    T["npm test"] --> HN["Red 'hardhat'<br/>(en memoria, se crea y destruye<br/>en cada ejecución)"]
  end
  subgraph REAL["Red real"]
    D["npm run deploy:ecochain"] --> E["Red 'ecochain'<br/>http://127.0.0.1:8545"]
    I["npm run interact:ecochain"] --> E
    C["npm run network:check"] --> E
  end
```

- **Los tests siguen en la red en memoria de Hardhat**, que es rápida, desechable y permite trucos
  como mover el reloj. Es lo correcto: un test no debe depender de una red externa.
- **El despliegue y la demo van contra la red real** con `--network ecochain`.
- **`ECOCHAIN_RPC_URL`** permite apuntar a otra máquina (p. ej. la VM de PT3) sin tocar código.
  Las claves también pueden venir de variables de entorno (en un servidor, desde *Secrets*).

**Errores típicos de configuración:**

| Síntoma | Causa |
|---|---|
| `chainId mismatch` | `chainId` en `hardhat.config.js` ≠ genesis |
| `invalid opcode` al desplegar | `evmVersion` del compilador más nuevo que las forks del genesis |
| `Sender account not authorized` | la cuenta que firma no está en `accounts-allowlist` |
| `Gas price below configured minimum` | falta `--min-gas-price=0` en el nodo o `gasPrice: 0` en Hardhat |
| `ECONNREFUSED 127.0.0.1:8545` | la red no está arrancada (`npm run network:status`) |

---

## 12. Práctica: replicarlo desde cero

Hay dos niveles. El **nivel A** monta la red **a mano**, nodo a nodo, sin los scripts: es donde se
aprende de verdad. El **nivel B** reproduce el proyecto tal como está.

### 0. Requisitos

```bash
java -version          # 21 o superior
# Besu 26.10.2: https://github.com/besu-eth/besu/releases/tag/26.10.2
# descomprime y añade bin/ al PATH, o exporta BESU=/ruta/besu-26.10.2/bin/besu
besu --version         # besu/v26.10.2/…
jq --version; curl --version; openssl version
```

### Nivel A: a mano, en una carpeta de pruebas

Hazlo en una carpeta **aparte** (p. ej. `~/lab-qbft`) para no tocar el proyecto. Es la red mínima:
4 validadores, sin nodo RPC, sin permisos. Después añadimos los permisos.

**A1. Plantilla del genesis.**

```bash
mkdir ~/lab-qbft && cd ~/lab-qbft
cat > qbft.json <<'EOF'
{
  "genesis": {
    "config": {
      "chainId": 1337001, "berlinBlock": 0, "londonBlock": 0, "shanghaiTime": 0, "cancunTime": 0,
      "zeroBaseFee": true,
      "qbft": { "blockperiodseconds": 2, "epochlength": 30000, "requesttimeoutseconds": 4 }
    },
    "nonce": "0x0", "timestamp": "0x0", "gasLimit": "0x1fffffffffffff", "difficulty": "0x1",
    "mixHash": "0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365",
    "coinbase": "0x0000000000000000000000000000000000000000", "alloc": {}
  },
  "blockchain": { "nodes": { "generate": true, "count": 4 } }
}
EOF
```

**A2. Que Besu genere el genesis y las claves de los 4 validadores.**

```bash
besu operator generate-blockchain-config --config-file=qbft.json --to=out --private-key-file-name=key
ls out/keys            # 4 carpetas, cada una con el nombre de una dirección
jq -r .extraData out/genesis.json     # ← la lista de validadores codificada en RLP
```

**A3. Una carpeta por nodo.**

```bash
i=0; for d in out/keys/*; do i=$((i+1)); mkdir -p n$i; cp "$d"/key "$d"/key.pub n$i/; done
```

**A4. Arrancar el nodo 1 (bootnode)** en una terminal:

```bash
besu --data-path=n1/db --genesis-file=out/genesis.json --node-private-key-file=n1/key \
  --p2p-host=127.0.0.1 --p2p-port=30303 --min-gas-price=0 --sync-mode=FULL \
  --rpc-http-enabled --rpc-http-port=8545 --rpc-http-api=ETH,NET,QBFT,ADMIN --host-allowlist=localhost,127.0.0.1
```

Verás `Waiting for peers` o similar: **no produce bloques** porque está solo (1 < quórum 3).

**A5. Su enode, y arrancar los nodos 2, 3 y 4** (una terminal por nodo):

```bash
BOOT="enode://$(sed 's/^0x//' n1/key.pub)@127.0.0.1:30303"
# nodo N = 2, 3, 4  (puertos distintos porque están en la misma máquina)
N=2; besu --data-path=n$N/db --genesis-file=out/genesis.json --node-private-key-file=n$N/key \
  --p2p-host=127.0.0.1 --p2p-port=$((30302+N)) --bootnodes="$BOOT" --min-gas-price=0 --sync-mode=FULL \
  --rpc-http-enabled --rpc-http-port=$((8544+N)) --rpc-http-api=ETH,NET,QBFT,ADMIN --host-allowlist=localhost,127.0.0.1
```

Al arrancar el **tercer** nodo verás en los logs `Imported #1`, `#2`…: **ya hay quórum** (3 de 4).
Esta es la demostración más clara del quórum que puedes hacer.

**A6. Comprobar.**

```bash
curl -s -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}' localhost:8545
curl -s -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"net_peerCount","params":[]}' localhost:8545
curl -s -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"qbft_getValidatorsByBlockNumber","params":["latest"]}' localhost:8545
```

**A7. Experimentos** (cada uno enseña algo):

| Experimento | Qué esperar | Qué aprendes |
|---|---|---|
| Ctrl+C en un nodo | bloques más lentos | cambio de ronda (8.3) |
| Ctrl+C en dos nodos | no hay bloques | quórum |
| Volver a arrancarlos | se recupera y sincroniza lo que se perdió | persistencia (`--data-path`) |
| Arrancar un nodo con otro `chainId` en su genesis | no conecta | el handshake compara genesis |
| Arrancar un nodo sin `--node-private-key-file` | conecta pero **no** valida | la identidad de validador es la clave |

**A8. Añadir permisos.** Crea `perm.toml` con los 4 enodes (`enode://<key.pub sin 0x>@127.0.0.1:<puerto>`)
y tu cuenta, y arranca todos los nodos añadiendo:

```bash
--permissions-nodes-config-file-enabled --permissions-nodes-config-file=perm.toml \
--permissions-accounts-config-file-enabled --permissions-accounts-config-file=perm.toml
```

Arranca un quinto nodo con una clave nueva: será rechazado. Esto es lo que hace `generate.sh`
(paso 6) de forma automática.

Si has llegado hasta aquí, **ya entiendes todo lo que hacen los scripts**: solo automatizan A1–A8,
añaden el nodo RPC y los static nodes, y separan el modo local del modo Docker.

### Nivel B: reproducir el proyecto

```bash
cd pt5-blockchain
npm install
npm test                         # 8/8 en la red en memoria de Hardhat

npm run network:generate         # data/: claves, genesis, permisos (UNA vez)
cat network/data/network.env     # mira qué ha creado
npm run network:start            # 5 nodos, espera bloques
npm run network:status           # cada nodo: activo, bloque, 4 peers
npm run network:check            # chainId, validadores, ~2 s/bloque, cuenta ajena rechazada

npm run deploy:ecochain          # → deployments/ecochain.json
npm run interact:ecochain        # ancla + recicla → 10 ECO
npm run interact:ecochain        # otra vez: "ya estaba registrado" (idempotente)

# Demos
network/local.sh stop-node validator4 && sleep 12 && npm run network:status
network/local.sh start-node validator4
cd network && source data/network.env
./qbft.sh vote remove "$VALIDATOR4_ADDRESS"; sleep 10; ./qbft.sh validators   # 3 validadores
./qbft.sh vote add "$VALIDATOR4_ADDRESS";    sleep 10; ./qbft.sh validators   # 4 otra vez
./qbft.sh discard "$VALIDATOR4_ADDRESS"; ./qbft.sh pending                    # votos limpios
cd .. && npm run network:stop
```

Si quieres **escribir los scripts tú mismo** como ejercicio, este es el orden lógico, porque cada
uno depende del anterior:

1. `qbftConfigFile.json` (las reglas)
2. `generate.sh` (pasos de la sección 5.2: cuentas → genesis → validadores → rpcnode → permisos y
   static-nodes → network.env)
3. `besu-node.sh` (la tabla de parámetros de la sección 5.4)
4. `local.sh` (start/stop/status sobre besu-node.sh)
5. `hardhat.config.js` (red `ecochain`) y `check-network.js`
6. `deploy.js` e `interact.js`
7. `docker-compose.yml` y `qbft.sh`

---

## 13. Diagnóstico de problemas

Lo primero, siempre: `npm run network:status` y `network/local.sh logs <nodo>`.

| Síntoma | Causa probable | Cómo verlo / arreglarlo |
|---|---|---|
| `start` se queda en «Esperando bloques…» | menos de 3 validadores conectados | `status`: ¿4 peers? Logs del validador |
| Un nodo con **1 peer** | depende solo del bootnode | static-nodes (fue el **problema 1** de las pruebas) |
| Peers = 0 y en el log `not permitted` | el enode no coincide con la allowlist (IP, puerto o clave) | compara `admin_nodeInfo.enode` con `permissions.toml` |
| En Docker los nodos no se aceptan | `permissions.toml` de modo local reutilizado | `run-$MODE` separado (fue el **problema 2**) |
| Un voto de validador «vuelve» solo | voto antiguo pendiente | `qbft.sh pending` → `discard` (fue el **problema 3**) |
| `Address already in use` | otro proceso usa el puerto (¿un `hardhat node` viejo?) | `ss -ltnp \| grep 8545` |
| Tras `generate --force` falla el deploy | claves nuevas, pero los nodos usan cadena vieja | `npm run network:reset` |
| Avisos sobre gas price 0 o bonsai + FULL | **informativos** | se pueden ignorar |

---

## 14. Autoevaluación

Intenta responder antes de abrir cada respuesta.

<details><summary>1. ¿Qué diferencia hay entre <code>data/validator1/key</code> y <code>data/accounts/platform.key</code>?</summary>

Las dos son claves secp256k1, pero la del validador la usa **Besu** como identidad P2P y para
firmar mensajes de consenso y sellos de bloque; la de platform la usa **Hardhat/la API** para firmar
transacciones. La primera aparece (como enode) en la `nodes-allowlist` y (como dirección) en
`extraData`; la segunda en `accounts-allowlist` y en `alloc`.
</details>

<details><summary>2. Con 4 validadores, ¿cuántos pueden caer? ¿Por qué no usamos 3?</summary>

Puede caer 1 (f = ⌊3/3⌋ = 1; quórum 3). Con 3 validadores el quórum es 2 pero f = 0: matemáticamente
no se tolera ningún fallo bizantino. 4 es el mínimo útil.
</details>

<details><summary>3. ¿Por qué con 3 de 4 validadores salen menos bloques?</summary>

Porque el proponente rota. Cuando le toca al caído, nadie recibe PROPOSAL, se agota el timeout
(4 s) y hay un cambio de ronda para que proponga otro.
</details>

<details><summary>4. ¿Qué pasa si cambias <code>blockperiodseconds</code> en el genesis de un solo nodo?</summary>

Su genesis tiene otro hash: es otra red. En el handshake los demás lo rechazan. El genesis debe ser
idéntico en todos.
</details>

<details><summary>5. Un ciudadano tiene una dirección que no está en la allowlist. ¿Puede recibir ECO? ¿Puede transferirlos?</summary>

Recibir sí: lo que se envía es la transacción de `platform`, y el ciudadano solo aparece como
argumento. Transferir por sí mismo no: tendría que firmar una transacción y su cuenta no está en
`accounts-allowlist`. Por eso las ampliaciones prevén vouchers firmados y canjes que envía la
plataforma (*relayer*).
</details>

<details><summary>6. ¿Por qué cada nodo tiene su propia copia de <code>permissions.toml</code>?</summary>

Porque Besu reescribe el fichero si cambias las listas por API (`perm_*`), y varios procesos
escribiendo el mismo fichero se pisarían.
</details>

<details><summary>7. ¿Por qué <code>run-local/</code> y <code>run-docker/</code> están separados?</summary>

Cada modo tiene enodes distintos (127.0.0.1:3030x frente a 172.30.20.x:30303). Si compartieran el
directorio, un modo heredaría el `permissions.toml` del otro, y los nodos no se aceptarían.
</details>

<details><summary>8. ¿Para qué sirve <code>evmVersion: "cancun"</code> y con qué debe cuadrar?</summary>

Le dice al compilador de Solidity qué instrucciones de la EVM puede usar. Debe coincidir con (o ser
anterior a) las forks activas en el genesis (`cancunTime: 0`).
</details>

<details><summary>9. ¿Por qué el rpcnode no expone ADMIN ni PERM, y por qué existe en lugar de usar un validador?</summary>

Es la puerta de la API y las herramientas. Si se ve comprometido, no debe poder cambiar permisos ni
peers. Además separa la carga de las consultas de la producción de bloques, y si cae no afecta al
consenso (no es validador).
</details>

<details><summary>10. ¿Qué hace exactamente <code>generate-blockchain-config</code> que nosotros no hacemos a mano?</summary>

Genera las claves de los N validadores y codifica sus direcciones en RLP dentro de `extraData` del
genesis.
</details>

<details><summary>11. ¿Qué es un enode y qué tres datos contiene?</summary>

`enode://<clave pública del nodo, 64 bytes hex>@<IP>:<puerto P2P>`. Identidad + dirección de red.
</details>

<details><summary>12. ¿Qué es la finalidad inmediata y por qué importa para las recompensas?</summary>

Un bloque cerrado por QBFT (con quórum de sellos COMMIT) nunca se revierte. En cuanto la API recibe
el recibo, puede dar la recompensa por definitiva, sin esperar confirmaciones.
</details>

<details><summary>13. ¿Por qué hay que hacer <code>discard</code> después de una votación?</summary>

El voto sigue pendiente en cada validador y se vuelve a incluir en sus bloques. Si después se toma
la decisión contraria, los votos viejos interfieren.
</details>

<details><summary>14. ¿Qué es el nonce de una transacción y qué problema evita?</summary>

Un contador por cuenta. Evita que la misma transacción firmada se ejecute dos veces (*replay*) y
fija el orden de las transacciones de esa cuenta.
</details>

---

## 15. Glosario

| Término | Significado |
|---|---|
| **Besu** | Cliente de Ethereum en Java (Linux Foundation). Soporta redes privadas, QBFT y permisos. |
| **BFT** | *Byzantine Fault Tolerance*: consenso que funciona con nodos que fallan o mienten (< 1/3). |
| **Bootnode** | Nodo conocido al que los demás preguntan para descubrir la red. |
| **chainId** | Número que identifica la red; va dentro de cada transacción firmada (EIP-155). |
| **Commit seal** | Firma de un validador aprobando un bloque; se guardan en `extraData`. |
| **devp2p / RLPx** | Protocolo P2P cifrado de Ethereum entre nodos. |
| **enode** | URL de identidad de un nodo: `enode://pub@ip:puerto`. |
| **Epoch** | Periodo de bloques tras el cual se limpian los votos de validadores. |
| **EVM** | Ethereum Virtual Machine: ejecuta los contratos de forma determinista. |
| **extraData** | Campo del bloque; en QBFT lleva validadores, voto, ronda y sellos (RLP). |
| **Finalidad** | Garantía de que un bloque no se revertirá. QBFT la da de inmediato. |
| **Fork (hard fork)** | Cambio de reglas de Ethereum (Berlin, London, Shanghai, Cancun…). |
| **Gas** | Unidad de coste computacional de una transacción. |
| **Genesis** | Bloque 0; define las reglas de la red. |
| **JSON-RPC** | Protocolo de peticiones JSON por HTTP para hablar con un nodo. |
| **keccak256** | Función hash de Ethereum. |
| **Nonce** | Contador de transacciones de una cuenta. |
| **Permissioned** | Red donde solo participan nodos/cuentas autorizados. |
| **Proponente** | Validador al que le toca armar el bloque en una ronda. |
| **QBFT** | Consenso BFT de Besu: PROPOSAL → PREPARE → COMMIT, con quórum ⌈2n/3⌉. |
| **Quórum** | Número mínimo de votos para aceptar un bloque. |
| **Recibo** | Resultado de una transacción minada: estado, gas usado, eventos. |
| **RLP** | *Recursive Length Prefix*: codificación binaria de Ethereum. |
| **Round change** | Cambio de ronda cuando la actual no cierra a tiempo. |
| **secp256k1** | Curva elíptica de las claves de Ethereum (y Bitcoin). |
| **Static nodes** | Nodos a los que se conecta siempre un nodo, sin descubrimiento. |
| **txpool** | Cola de transacciones pendientes de entrar en un bloque. |
| **Validador** | Nodo que vota y firma bloques en QBFT. |
| **wei** | Unidad mínima de ETH: 1 ETH = 10¹⁸ wei. |
