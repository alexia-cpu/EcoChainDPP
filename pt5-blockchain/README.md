# EcoChain DPP — Blockchain (PT5)

PT5 es la capa blockchain de EcoChain. Hace dos cosas:

1. **Registra cada etapa del ciclo de vida de un envase** (emisión del DPP, envío, venta, reciclaje…)
   guardando un **hash** de los datos, no los datos.
2. **Recompensa el reciclaje** con el token **ECO** (ERC-20, 0 decimales), una sola vez por envase.

Todo vive en el contrato [`EcoChainRegistry`](contracts/EcoChainRegistry.sol), que se ejecuta en
**nuestra propia red privada EVM**: Hyperledger Besu, consenso QBFT, 4 validadores + 1 nodo RPC,
chainId `202611`, gas gratis y solo cuentas y nodos autorizados. Hardhat se usa como herramienta para
compilar, testear y desplegar.

La blockchain demuestra que un registro **no se ha modificado** después de publicarse. No demuestra que
el dato original fuera verdadero, y no guarda datos personales: el DPP completo vive en la base de
datos de PT2.

## Índice

1. [Arranque rápido](#1-arranque-rápido)
2. [Integración con la API (PT2)](#2-integración-con-la-api-pt2)
3. [El contrato `EcoChainRegistry`](#3-el-contrato-ecochainregistry)
4. [La red privada (Besu + QBFT)](#4-la-red-privada-besu--qbft)
5. [Despliegue en la VM](#5-despliegue-en-la-vm)
6. [Demo y herramientas](#6-demo-y-herramientas)
7. [Seguridad y limitaciones](#7-seguridad-y-limitaciones)
8. [Estructura del paquete](#8-estructura-del-paquete)
9. [Trabajo futuro](#9-trabajo-futuro)

---

## 1. Arranque rápido

Requisitos: Docker o Podman (o, en modo local, Besu 26.10.2 + Java 21), `jq`, `curl` y `openssl`.

```bash
pt5-blockchain/ecochain.sh up       # 1.ª vez ~1-5 min: genera la red, la arranca y despliega el contrato
```

`up` se puede repetir siempre (salta lo que ya está hecho). Al final deja la configuración de la API en
`network/data/api.env` (secreto, no se versiona).

| Comando `ecochain.sh` | Qué hace |
|---|---|
| `up` (`--docker` / `--local`) | Genera, arranca, despliega, registra empresas y escribe `api.env` |
| `status` | Estado de los nodos y dirección del contrato |
| `down` | Para la red (conserva la cadena) |
| `reset` | Borra la cadena (mantiene claves); el siguiente `up` redespliega |
| `check` | chainId, validadores, ritmo de bloques, peers y permisos |
| `demo` | Ciudadanos con ECO y envases con historial (`deployments/demo.json`) |
| `reward 0x<wallet> [n]` | Da `n` ECO a una wallet (p. ej. la de un usuario de la app) |
| `stop-node` / `start-node validatorN` | Tumbar y levantar un validador (tolerancia a fallos) |
| `logs [nodo]` | Ver los logs |

Desarrollo del contrato (sin red, usa la red en memoria de Hardhat):

```bash
nvm use && npm install
npm run compile
npm test                    # 8 passing
```

Scripts `npm` contra la red privada: `network:generate | network:start | network:status |
network:stop | network:reset | network:check`, `deploy:ecochain`, `entities:ecochain` e
`interact:ecochain`.

---

## 2. Integración con la API (PT2)

La API no calcula hashes ni firma transacciones: lo hace el **gateway**
[`clients/python/ecochain_gateway.py`](clients/python/ecochain_gateway.py), que encuentra solo la red,
el contrato y las claves.

### 2.1 Uso desde Python

Añadir `web3==8.0.0` a `backend/requirements.txt` y:

```python
import sys
from pathlib import Path
# El gateway: en el contenedor (api.compose.yml) en /pt5; si no, en pt5-blockchain/ del repo
for pt5 in (Path("/pt5"), *(d / "pt5-blockchain" for d in Path(__file__).resolve().parents)):
    if (pt5 / "clients/python/ecochain_gateway.py").is_file():
        sys.path.insert(0, str(pt5 / "clients/python"))
        break
from ecochain_gateway import get_gateway, ChainUnavailable  # noqa: E402

chain = get_gateway()          # una instancia para toda la API

chain_account = chain.register_entity(entity_did, entity_eth_address)   # POST /entities
r = chain.anchor(product_id, version, jwt, issuer_did, "DPP_ISSUED")    # DPP, versión o DTE
r = chain.record_recycling(product_id, citizen_wallet, amount)          # depósito aceptado
chain.anchor_matches(product_id, version, jwt)                          # True / False / None
chain.balance_of(wallet)                                                # saldo ECO
```

- `version`: contador de etapas **por envase** (1, 2, 3…). El contrato solo exige que no se repita.
- `stepType`: `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED` o `RECYCLED`.
- El JWT se pasa **exacto** como se guardó: cualquier cambio de un byte cambia el hash.
- `amount` lo decide la API según el material: pila 20, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3.

| Resultado | Qué hace la API |
|---|---|
| `r.status == "CONFIRMED"` | Guardar `r.tx_hash`. Repetir algo ya anclado con el mismo JWT devuelve el `tx_hash` original |
| `r.status == "FAILED"` | `r.reason` dice por qué (`already recycled`, `untrusted signer`, …) |
| `wait=False` → `"PENDING"` | Responde enseguida; más tarde `chain.confirm(r.tx_hash)` |
| excepción `ChainUnavailable` | Red parada: dejar `PENDING` y reintentar |

Prueba del flujo completo contra la red: `python clients/python/smoke_test.py` → `Todo correcto`.

### 2.2 Variables `ECOCHAIN_*`

`ecochain.sh up` las escribe en `network/data/api.env`. **Salen de la red donde está desplegado el
contrato**: las claves de un portátil no sirven en la VM (cada red genera las suyas).

| Variable | Qué es |
|---|---|
| `ECOCHAIN_RPC_URL` | Nodo RPC; admite varias separadas por comas (el gateway usa la que responde) |
| `ECOCHAIN_CHAIN_ID` | `202611` |
| `ECOCHAIN_CONTRACT_ADDRESS` | Dirección del contrato (cambia tras cada `reset`) |
| `ECOCHAIN_ADMIN_KEY` | Clave del admin: registra empresas y emisores |
| `ECOCHAIN_PLATFORM_KEY` | Clave de la plataforma: reciclajes y DTE de reciclaje |
| `ECOCHAIN_RELAYER_KEYS` | Claves de las empresas, separadas por comas |

Sin comillas en los valores, y reiniciar la API tras cambiarlas. Son **claves privadas**: nunca al
repo, a la imagen Docker ni a un chat.

| La API corre… | `ECOCHAIN_RPC_URL` |
|---|---|
| En el mismo host, sin contenedor | `http://127.0.0.1:8545` |
| En un contenedor unido a la red `ecochain-network_ecochain` | `http://rpcnode:8545` |
| En otra VM con el RPC publicado en la IP de la VM | `http://<IP>:8545` |

### 2.3 API en contenedor

[`network/api.compose.yml`](network/api.compose.yml) une la API a la red de los nodos, le pasa
`api.env` y monta el gateway en `/pt5`:

```bash
docker compose -f pt2-dpp-api/backend/docker-compose.yml -f pt5-blockchain/network/api.compose.yml up --build
```

En la VM (compose propio) basta con añadir al servicio `api`:

```yaml
services:
  api:
    env_file: [.env.production, pt5-blockchain/network/data/api.env]
    networks: [default, ecochain]
networks:
  ecochain:
    external: true
    name: ecochain-network_ecochain     # la crea ecochain.sh up → arrancar la red ANTES que la API
```

### 2.4 Cuentas y empresas

| Cuenta | `companyId` | Rol | Para qué |
|---|---|---|---|
| `admin` | — | `DEFAULT_ADMIN_ROLE` | `setCompany` / `setIssuer` (alta y baja de entidades) |
| `platform` | `keccak256("did:web:api.ecochain.local:v1:platform")` | `RELAYER_ROLE` | DTE de reciclaje y `recordRecycling` |
| `hacendado`, `caljordi`, `puntverd` | `keccak256(DID de la entidad)` | `RELAYER_ROLE` | Anclar los DPP y DTE de esa entidad |
| `entity01` … `entity08` | libre hasta `register_entity` | — | Entidades nuevas creadas por el admin |

Las empresas de la demo ([`config/entities.json`](config/entities.json)) y la plataforma quedan
registradas al desplegar, con sus emisores. Solo las cuentas de `network/data/accounts/` pueden enviar
transacciones (la red rechaza las demás): por eso hay cuentas de reserva.

### 2.5 Errores frecuentes al conectar

| Mensaje | Causa → solución |
|---|---|
| `configuración ... incompleta (falta 'ECOCHAIN_...')` | Falta una variable: la API arranca **sin** blockchain (todo `PENDING`) |
| `sin conexión con el nodo (ConnectionError)` | URL incorrecta (ver tabla 2.2) |
| `sin conexión con el nodo (HTTPError)` | 403 `Host not authorized`: host fuera de `--host-allowlist` (`network/besu-node.sh`) |
| `chainId ... != 202611` | La URL apunta a otra red |
| `no hay contrato en 0x...` | Contrato de otra red, o la red se borró: volver a coger `api.env` |
| `AccessControlUnauthorizedAccount` / `not authorized by the network` | Claves de otra red |
| `company mismatch` | La empresa no tiene cuenta asignada en `ECOCHAIN_RELAYER_KEYS` |
| Todo en `PENDING` sin errores | La API no carga el `env_file` (`env \| grep -c ECOCHAIN_` debe dar ≥ 6) |

---

## 3. El contrato `EcoChainRegistry`

Solidity `0.8.24` (`evmVersion: cancun`). Hereda de OpenZeppelin `ERC20` (token ECO) y
`AccessControl` (roles).

### 3.1 Modelo de datos

```text
dppKey    = keccak256(productId)          # mismo valor para todas las etapas y empresas
companyId = keccak256(DID de la entidad)  # no cambiar el DID una vez que la empresa ha escrito
stepType  = "SHIPPED" en ASCII rellenado a bytes32
```

Una etapa se identifica por `(dppKey, version)` y se guarda como:

```text
DppStep {
    version:    uint16   // nº de etapa
    companyId:  bytes32  // empresa responsable
    stepType:   bytes32  // DPP_ISSUED, SHIPPED, SOLD, RECYCLED…
    dataDigest: bytes32  // hash de los datos guardados fuera de la cadena
    recordedAt: uint64   // timestamp del bloque
    recordedBy: address  // cuenta que envió la transacción
}
```

Ejemplo de historial de un envase:

```text
(dppKey, 1) → Hacendado  / DPP_ISSUED
(dppKey, 2) → Hacendado  / SHIPPED
(dppKey, 3) → Cal Jordi  / SOLD
(dppKey, 4) → plataforma / RECYCLED
```

Hashes de un JWT (los calcula el gateway):

```text
credentialDigest = sha256(JWT completo)            # huella de la credencial
signingHash      = sha256(cabecera.payload)        # lo que firmó el emisor
```

La firma JWS ES256K trae `r || s` pero no `v`: el gateway prueba `v = 27` y `v = 28` y se queda con el
que recupera al emisor esperado.

### 3.2 Estado

| Variable | Tipo | Uso |
|---|---|---|
| `RELAYER_ROLE` | `bytes32` | Permiso de escritura de las empresas |
| `_anchors` | `mapping(bytes32 => mapping(uint16 => bytes32))` | Digest por producto y versión |
| `_steps` | `mapping(bytes32 => DppStep[])` | Historial ordenado de etapas |
| `recycled` | `mapping(bytes32 => bool)` | Evita cobrar dos veces el mismo envase |
| `trustedIssuers` | `mapping(address => bool)` | Emisores de credenciales autorizados |
| `companyIdOf` | `mapping(address => bytes32)` | Empresa asociada a cada cuenta |

El **constructor** (`relayer`, `companyId`) da `DEFAULT_ADMIN_ROLE` a quien despliega y registra la
primera empresa (la plataforma). El despliegue registra después el resto de `config/entities.json`.

### 3.3 Funciones

| Función | Quién | Qué hace |
|---|---|---|
| `setIssuer(issuer, trusted)` | admin | Autoriza o revoca un emisor de credenciales |
| `setCompany(companyId, account, enabled)` | admin | Asocia (o quita) una cuenta a una empresa y le da (o quita) `RELAYER_ROLE` |
| `anchorDpp(dppKey, version, companyId, stepType, dataDigest)` | relayer | Registra una etapa ya validada fuera de la cadena |
| `anchorDppSigned(dppKey, version, credentialDigest, companyId, stepType, signingHash, v, r, s)` | relayer | Igual, pero comprueba la firma con `ecrecover` y exige un emisor de `trustedIssuers`. **Es la recomendada** |
| `recordRecycling(dppKey, citizen, amount)` | relayer | Marca el envase como reciclado y acuña `amount` ECO al ciudadano |
| `getAnchor(dppKey, version)` | cualquiera (`view`) | Digest de una etapa |
| `getSteps(dppKey)` | cualquiera (`view`) | Historial completo, en orden de registro (la última es `steps[length-1]`) |
| `recycled(dppKey)`, `balanceOf(addr)`, `companyIdOf(addr)`, `trustedIssuers(addr)` | cualquiera (`view`) | Getters públicos |

Las escrituras internas siguen el patrón **externa protegida → interna con la lógica**
(`setCompany` → `_setCompany`, `anchorDpp*` → `_anchor`), para poder reutilizar la lógica desde el
constructor sin pasar por el control de rol. `recordRecycling` sigue *checks → effects →
interactions*: marca `recycled` antes de acuñar.

### 3.4 Eventos

| Evento | Se emite en |
|---|---|
| `DppAnchored(dppKey⁎, version, companyId⁎, stepType, digest, recordedBy⁎)` | `_anchor` |
| `Recycled(dppKey⁎, citizen⁎, amount)` | `recordRecycling` |
| `IssuerSet(issuer⁎, trusted)` | `setIssuer` |
| `CompanySet(companyId⁎, account⁎, enabled)` | `_setCompany` |

⁎ = `indexed` (se puede filtrar por ese campo). Los eventos van a los logs del recibo: el contrato no
los puede leer, pero sí la API, el explorador y cualquier auditor. Sirven de **historial** de cambios
de permisos que el estado (que solo guarda el valor actual) no conserva.

### 3.5 Invariantes y errores

El contrato garantiza:

- no se repite una etapa (`dppKey`, `version`);
- una cuenta no puede escribir con el `companyId` de otra empresa, y una empresa no registrada no
  puede escribir;
- un emisor no autorizado (o revocado) no valida una etapa firmada;
- un envase no cobra dos veces;
- no se aceptan hashes vacíos ni la dirección cero.

| Error | Significado |
|---|---|
| `already anchored` | La pareja `dppKey + version` ya existe |
| `company mismatch` | La cuenta escribe con el ID de otra empresa |
| `untrusted signer` | Firmante no autorizado o firma que no corresponde al hash |
| `already recycled` | Ese envase ya recibió recompensa |
| `empty digest` / `empty company id` | Hash o ID vacío |
| `zero address` | Dirección no válida |
| `account already assigned` | La cuenta ya pertenece a una empresa |
| `AccessControlUnauthorizedAccount` | Falta el rol requerido |

Lo que **no** controla el contrato (lo decide PT2): el significado y el orden de los `stepType`, que
las versiones sean consecutivas, que exista una etapa antes del reciclaje, el importe por material,
los estados `PENDING` / `CONFIRMED` / `FAILED` y qué ve el ciudadano.

### 3.6 Flujos

```text
Etapa:     PT2 recibe DPP → PT6 valida JWT/DID → gateway calcula dppKey y hashes
           → cuenta de la empresa llama anchorDppSigned → contrato valida rol, empresa, firma y duplicado
           → guarda la etapa y emite DppAnchored → PT2 guarda anchor_tx_hash

Reciclaje: PT1 clasifica y envía el depósito → PT2 aplica reglas → platform llama recordRecycling
           → recycled[dppKey] = true → _mint → emite Recycled → PT2 guarda reward_tx_hash → PT4 lo muestra
```

---

## 4. La red privada (Besu + QBFT)

### 4.1 Por qué una red propia y no Hardhat

| | Red de Hardhat | Red EcoChain |
|---|---|---|
| Nodos | 1 proceso | 5 nodos conectados por P2P |
| Consenso | Ninguno | QBFT: 4 validadores votan cada bloque |
| Tolerancia a fallos | Ninguna | Sigue con 3 de 4 validadores |
| Persistencia | Se borra al pararla | Cadena en disco |
| Quién escribe | Cualquiera (claves públicas) | Solo cuentas de la allowlist |
| chainId | 31337 | 202611 (propio) |

Es el modelo de los consorcios reales (Alastria, EBSI): los participantes se conocen, no se paga gas y
no depende de una red pública. Los tests siguen usando la red en memoria de Hardhat (son tests del
contrato, y así tardan 2 s).

### 4.2 Arquitectura

```
                    Red P2P — malla completa, solo nodos autorizados
   ┌─────────────┬─────────────┬─────────────┬─────────────┬───────────────┐
   │ validator1  │ validator2  │ validator3  │ validator4  │   rpcnode     │
   │ (bootnode)  │             │             │             │ (no valida)   │
   │ RPC :8546   │ RPC :8547   │ RPC :8548   │ RPC :8549   │ RPC :8545 ◄───┼── Hardhat, API, explorador
   │ métr :9545  │ métr :9546  │ métr :9547  │ métr :9548  │ métr :9549    │
   └─────────────┴─────────────┴─────────────┴─────────────┴───────────────┘
```

- **Validadores:** guardan la cadena, proponen y votan bloques. Su RPC es solo para administrarlos.
- **Nodo RPC:** guarda la cadena y ejecuta las transacciones, pero no vota. Los clientes solo hablan
  con él: si alguien lo satura, el consenso sigue.
- **Puertos:** todo se publica solo en `127.0.0.1`, salvo el JSON-RPC del nodo RPC, que en Docker
  también se publica en la IP de la VM (`172.16.4.60:8545`) para que lleguen las otras VMs del
  proyecto. P2P va por la red interna de Docker `172.30.20.0/24` y no se publica.

### 4.3 Genesis

[`network/qbftConfigFile.json`](network/qbftConfigFile.json) → `generate.sh` → `data/genesis.json`.
Todos los nodos deben arrancar con **el mismo genesis byte a byte**, o no se reconocen como la misma red.

| Campo | Valor | Para qué |
|---|---|---|
| `chainId` | 202611 | Identifica la red; va en cada transacción firmada (protección *replay*, EIP-155) |
| `berlin…cancunTime` | 0 | Forks activas: por eso Hardhat compila con `evmVersion: "cancun"` |
| `zeroBaseFee` | true | Comisión base 0 |
| `qbft.blockperiodseconds` | 2 | Un bloque cada 2 s |
| `qbft.requesttimeoutseconds` | 4 | Sin bloque en 4 s → cambio de ronda |
| `extraData` | RLP | **Lista inicial de validadores** |
| `alloc` | admin, platform | Saldo inicial (no se gasta, pero evita fallos de herramientas) |

### 4.4 Claves e identidades

| Tipo | Ficheros | Para qué |
|---|---|---|
| Clave de nodo | `data/validatorN/key`, `data/rpcnode/key` | Identidad P2P (`enode://<pubkey>@IP:puerto`); en un validador, además firma votos y bloques |
| Cuenta | `data/accounts/*.key` | Firma transacciones |

Ambas son secp256k1 (la misma curva que las firmas ES256K de PT2). Dirección =
`keccak256(clave pública)[últimos 20 bytes]`.

Los nodos se conectan con `--static-nodes-file` (malla completa, 4 peers cada uno) y `validator1` hace
de bootnode. Cada nodo rechaza a quien no esté en su `nodes-allowlist`.

### 4.5 Consenso QBFT

Para cada bloque: **PROPOSE** (el proponente del turno, que rota, arma el bloque) → **PREPARE** (cada
validador lo comprueba y lo acepta) → **COMMIT** (firma) → con quórum, el bloque es definitivo.

Quórum = ⌈2n/3⌉ → con n = 4 hacen falta **3 votos**. Tolera f = ⌊(n−1)/3⌋ = **1 validador caído o
malicioso**.

| Validadores activos | Resultado |
|---|---|
| 4 de 4 | Normal: 1 bloque cada 2 s |
| 3 de 4 | Sigue, algo más lenta (cuando le toca al caído se espera el timeout de 4 s) |
| 2 de 4 | Se para, pero **nunca** crea un bloque inválido. Al volver uno se recupera (hasta ~1 min, porque los timeouts se duplican: 4, 8, 16 s…) |

**Finalidad inmediata:** un bloque aceptado no se revierte nunca. Para la API, incluida = confirmada.

**Gobierno:** la lista de validadores cambia por votación (`qbft_proposeValidatorVote`); se aplica
cuando vota más de la mitad. Lo gestiona [`network/qbft.sh`](network/qbft.sh).

### 4.6 Permisos y gas

```toml
nodes-allowlist=["enode://…", …]          # quién puede conectarse
accounts-allowlist=["0x<admin>", …]        # quién puede enviar transacciones
```

Una transacción de una cuenta fuera de la lista se rechaza con `Sender account not authorized to send
transactions`. Las **lecturas** siguen abiertas. Los ciudadanos nunca envían transacciones: la
plataforma lo hace por ellos.

Gas gratis = `zeroBaseFee` + `--min-gas-price=0` en los nodos + `gasPrice: 0` en Hardhat. El gas se
sigue **contando** (limita el cómputo por bloque); lo que frena el spam es la allowlist, no el precio.

| Nodo | APIs JSON-RPC |
|---|---|
| rpcnode | `ETH, NET, WEB3, QBFT, TXPOOL` |
| validadores | lo anterior + `ADMIN, PERM` |

Otras opciones de los nodos ([`network/besu-node.sh`](network/besu-node.sh)):

- `--host-allowlist=localhost,127.0.0.1,<nodo>,172.16.4.60`: solo se atienden peticiones dirigidas a
  esos nombres. Con otro, el nodo responde 403 `Host not authorized`.
- `--rpc-max-logs-range=0`: sin límite de bloques en `eth_getLogs`. Por defecto Besu admite 5000, y
  el gateway, al reintentar algo ya anclado o reciclado, busca la transacción original desde el
  bloque 0. Con el límite, en cuanto la cadena supera los 5000 bloques (unas 3 h) ese reintento falla
  con `Requested range exceeds maximum RPC range limit`.

### 4.7 Recorrido de una transacción (`recordRecycling`)

```text
cliente (ethers / web3.py)
  1. Codifica la llamada con el ABI (chainId 202611, gasPrice 0, nonce) y la firma con la clave de platform
rpcnode :8545 — eth_sendRawTransaction
  2. Recupera el firmante → ¿está en accounts-allowlist? → txpool → la difunde a los validadores
validador proponente
  3. La mete en el bloque y la ejecuta en la EVM:
     onlyRole(RELAYER_ROLE) ✓ → require(!recycled) ✓ → recycled = true → _mint → emit Recycled
  4. PROPOSE → PREPARE → COMMIT (3 de 4)
los 5 nodos
  5. Importan el bloque y re-ejecutan: todos llegan al mismo estado
cliente
  6. Recibe el recibo (bloque, gas, eventos). Ya es definitivo.
```

Si un `require` falla, la transacción entra en el bloque como **revertida**, sin cambiar el estado.

### 4.8 Puertos

| Nodo | JSON-RPC | Métricas | P2P (solo modo local) |
|---|---|---|---|
| rpcnode | 8545 (+ `172.16.4.60:8545` en Docker) | 9549 | 30307 |
| validator1…4 | 8546…8549 | 9545…9548 | 30303…30306 |

En Docker se puede ajustar por máquina con `network/.env` (no versionado):

| Variable | Por defecto | Para qué |
|---|---|---|
| `BESU_RESTART` | `unless-stopped` | `no` en un portátil, para que la red no arranque sola al encender |
| `RPC_LAN_BIND` | `172.16.4.60:8545` | Dónde se publica el RPC para las otras VMs. En una máquina sin esa IP: `127.0.0.1:18545` |

### 4.9 Uso directo de `network/`

```bash
network/generate.sh              # claves, genesis, permisos → data/ (secreto). --accounts añade cuentas
network/local.sh start|status|stop|reset|stop-node|start-node
cd network && HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d

source network/data/network.env
network/qbft.sh validators
network/qbft.sh vote remove "$VALIDATOR4_ADDRESS"   # y luego: vote add / discard
```

---

## 5. Despliegue en la VM

Todo va en contenedores (Podman o Docker): en la VM **no** hace falta Besu, Java ni Node. Probado con
Podman 6.1 + podman-compose 1.6 sin root y con Docker 29.

**Requisitos:** ~2,5 GB de RAM (5 JVM), ~1,5 GB de disco, `jq`, `curl`, `openssl`, y que la subred
`172.30.20.0/24` esté libre (`ip route | grep 172.30.20` debe salir vacío).

```bash
cd /opt/ecochain/pt5-blockchain
./ecochain.sh up          # con el MISMO usuario que la API, nunca con sudo → "== Blockchain lista"
./ecochain.sh status
./ecochain.sh check
```

Para que arranque sola tras reiniciar la VM (Podman sin root, una vez):

```bash
sudo loginctl enable-linger $USER
systemctl --user enable --now podman-restart.service
```

Después, conectar la API como en [§2.3](#23-api-en-contenedor). **Orden:** primero la red, después la API.

| Operación | Comando |
|---|---|
| Copia de seguridad | `./ecochain.sh down && tar czf ~/ecochain-$(date +%F).tgz network/data deployments && ./ecochain.sh up` |
| Actualizar el código | `git pull && ./ecochain.sh up` |
| Borrar y redesplegar | `./ecochain.sh reset && ./ecochain.sh up` (cambia la dirección del contrato → recrear la API) |

| Problema | Solución |
|---|---|
| La red no produce bloques, `Permission denied` en `data/` | Se ejecutó con `sudo`: `sudo chown -R $USER: network/data` y `up` |
| `Permission denied` con SELinux en Enforcing | Añadir `:z` a los volúmenes del compose (no probado) |
| `Address already in use` | Otro proceso usa 8545-8549 / 9545-9549 (`ss -ltnp`) |
| `cannot assign requested address` en `172.16.4.60` | La máquina no es la VM: `RPC_LAN_BIND=127.0.0.1:18545` en `network/.env` |
| `Requested range exceeds maximum RPC range limit` | Nodos arrancados sin `--rpc-max-logs-range=0`: `git pull`, `./ecochain.sh down && ./ecochain.sh up` |
| La API no resuelve `rpcnode` | No está en la red `ecochain-network_ecochain`, o arrancó antes que la red |

> ⚠️ `network/data/` contiene **claves privadas**. Si se pierde hay que crear una red nueva.

---

## 6. Demo y verificación

```bash
./ecochain.sh demo                     # 5 ciudadanos con 8-27 ECO y 9 envases con historial (7 reciclados)
./ecochain.sh reward 0x<wallet> 50
./ecochain.sh stop-node validator4     # la red sigue con 3 de 4
./ecochain.sh start-node validator4
```

| Prueba | Qué comprueba |
|---|---|
| `npm test` | Contrato, en la red en memoria de Hardhat: etapas, varias empresas, duplicados, permisos, firma ES256K real, reciclaje único |
| `./ecochain.sh check` | chainId, 4 validadores, un bloque cada ~2 s, peers y rechazo de una cuenta no autorizada |
| `npm run interact:ecochain` | Anclaje firmado + reciclaje + saldo contra la red real (se puede repetir) |
| `python clients/python/smoke_test.py` | El gateway de la API: ciclo de vida completo con los JWT de PT2, reintentos idempotentes, recompensa y alta/baja de entidades |

Resultados verificados (Besu 26.10.2): 1 bloque cada 2,0 s, 4 peers por nodo, cuenta extraña
rechazada, `anchorDppSigned` ≈ 219.000 gas, `recordRecycling` ≈ 80.000-96.000 gas (más la primera vez
que una wallet recibe ECO), la cadena sobrevive a un reinicio, y la votación quita y añade un
validador en menos de 12 s.

---

## 7. Seguridad y limitaciones

- **Privacidad:** la blockchain no oculta lecturas. Solo se guardan hashes; los datos personales y el
  DPP completo se quedan fuera de la cadena. El contrato garantiza **integridad, no privacidad**.
- **Claves:** todas en `network/data/` (permisos `600`, ignoradas por Git). En un servidor, como
  Secrets (`ECOCHAIN_ADMIN_KEY`, …).
- **Superficie expuesta:** solo el JSON-RPC del nodo RPC, y solo en la red interna de las VMs
  (`172.16.4.60:8545`). Cualquiera de esa red puede leer la cadena, pero no escribir: la allowlist de
  cuentas rechaza las transacciones ajenas. Los validadores nunca atienden a clientes.
- **Consenso:** quien controle 2 de 4 validadores puede **parar** la red; para crear bloques inválidos
  haría falta controlar 3. En la demo los 4 son nuestros; en un consorcio real cada participante
  tendría el suyo.
- **Mint sin tope:** cualquier cuenta con `RELAYER_ROLE` puede acuñar cualquier `amount`. Lo mitiga
  que solo cuentas nuestras pueden enviar transacciones.
- El admin puede registrar o revocar empresas y emisores a voluntad.
- El contrato no obliga a anclar una etapa antes de reciclar ni a usar versiones consecutivas.
- Toda la red corre en una sola máquina (VM2): es una red real, pero no reparte el riesgo físico.

---

## 8. Estructura del paquete

| Ruta | Contenido |
|---|---|
| `contracts/EcoChainRegistry.sol` | El contrato |
| `test/EcoChainRegistry.test.js` | Tests (permisos, firmas, reciclaje) |
| `abi/EcoChainRegistry.json` | ABI que consume el backend |
| `ecochain.sh` | Comando único: red + despliegue + `api.env` + demo |
| `clients/python/` | `ecochain_gateway.py` (gateway de la API) y `smoke_test.py` |
| `config/entities.json` | Empresas de la demo: cuenta, DID, emisor; cuentas de reserva |
| `scripts/` | `deploy.js`, `entities.js`, `interact.js`, `demo.js`, `check-network.js`, `wait-network.js` |
| `network/` | Red Besu: `generate.sh`, `besu-node.sh`, `local.sh`, `qbft.sh`, `docker-compose.yml`, `podman.compose.yml`, `api.compose.yml` |
| `network/data/` | **Generado y secreto**: claves, genesis, permisos, `api.env` (no versionado) |
| `deployments/` | Dirección del contrato y datos de la demo (no versionado) |
| `test-vectors/` | Firma ES256K real (de los JWT de ejemplo de PT2) usada en los tests, el despliegue y la demo |

---

## 9. Trabajo futuro

- **Contrato `EcoToken`:** recompensa fijada por material dentro del contrato (con `MAX_REWARD`),
  `MINTER_ROLE` propio, límites diarios y `pause()`.
- **Ciudadanos sin wallet y canje:** vales EIP-712 y canje en tiendas quemando ECO, firmado por el
  ciudadano y enviado por la plataforma (gasless).
- **Gobierno:** multifirma 2 de 3 + `TimelockController` como único admin.
- **Calidad:** cobertura al 100 %, *fuzzing* de invariantes con Foundry, Slither y un job de CI.
- **Operación:** Blockscout y Prometheus + Grafana (las métricas ya están activas en 9545-9549);
  repartir los nodos entre VMs (con 2 VMs, perder una para la red: hay que pensarlo con PT3).
