# PT5 · Blockchain

Responsable: Lucas Díaz López.

Esta carpeta contiene la parte blockchain de EcoChain: el smart contract `EcoChainRegistry`, la red
privada en la que se ejecuta y el cliente Python que usa la API de PT2 para hablar con ella.

El contrato hace dos cosas:

- Guarda una huella (hash) de cada credencial del ciclo de vida de un envase: el DPP del fabricante,
  sus versiones y los eventos de trazabilidad (envío, recepción, venta, reciclaje). Los datos en sí
  se quedan en la base de datos de PT2; en la cadena solo hay hashes, para poder demostrar después
  que una credencial no se ha modificado.
- Emite el token ECO (ERC-20, sin decimales) como recompensa cuando un envase se recicla. Cada envase
  solo puede cobrar una vez. La cantidad la decide la API según el material: pilas 20, ropa 15,
  metal 10, vidrio 10, plástico 5 y cartón 3.

La red es una red Ethereum privada propia: cuatro nodos validadores y un nodo RPC con Hyperledger
Besu, consenso QBFT y chainId 202611. No usamos ninguna red pública.

## Contenido

```
contracts/EcoChainRegistry.sol   el contrato
test/                            tests del contrato (Hardhat)
abi/EcoChainRegistry.json        ABI que usa la API
clients/python/                  gateway para la API (ecochain_gateway.py) y prueba de integración
network/                         configuración y scripts de la red Besu
scripts/                         despliegue, alta de empresas, demo y comprobación de la red
config/entities.json             empresas de la demo (Hacendado, Cal Jordi, Punt Verd) y cuentas libres
test-vectors/vectors.json        firma ES256K real de un DPP de ejemplo, para tests y demo
ecochain.sh                      script principal: levanta la red y despliega el contrato
```

## Cómo encaja con el resto del proyecto

PT5 no tiene interfaz propia: todo pasa por la API de PT2.

La API (`pt2-dpp-api/backend/app/blockchain.py`) usa una copia del gateway y del ABI que está en
`pt2-dpp-api/backend/vendor/pt5/`. La copia es necesaria porque la imagen Docker de la API solo
incluye `pt2-dpp-api/`. Si cambian `clients/python/ecochain_gateway.py` o el ABI, hay que copiarlos
también allí.

La API no espera a la blockchain. Cada operación se apunta en la tabla `chain_jobs` y un hilo en
segundo plano la envía. Mientras tanto la respuesta sale con estado `PENDING`, y pasa a `CONFIRMED`
con su hash de transacción cuando el bloque se confirma (unos segundos). Si la red está caída, los
trabajos se reintentan cada 30 s y la API sigue funcionando. El detalle está en
`pt2-dpp-api/docs/interfaces.md`, §2.

| Cuándo | Qué se llama en el contrato |
|---|---|
| Un administrador da de alta o desactiva una entidad | `setCompany` y `setIssuer` |
| Se registra un DPP, una versión o un evento | `anchorDppSigned` |
| Se acepta un depósito de reciclaje | `anchorDppSigned` (evento de reciclaje) y `recordRecycling` |
| `/dpp/{id}/verify` | `getAnchor`, para el campo `onChainAnchorMatches` |
| `/users/me` | `balanceOf`, para el saldo de ECO que enseña la web app |

## El contrato

`EcoChainRegistry` hereda de `ERC20` y `AccessControl` de OpenZeppelin. Está escrito en Solidity
0.8.24.

### Identificadores

Un envase se identifica en la cadena por `dppKey = keccak256(productId)`, donde `productId` es la URL
de su QR. Cada empresa tiene un `companyId = keccak256(DID)`. Cada credencial anclada es una etapa
`(dppKey, version)`, con `version` = 1, 2, 3… en el orden en que la API las registra. De cada etapa se
guarda:

```
version, companyId, stepType, dataDigest, recordedAt (hora del bloque), recordedBy (cuenta que la envió)
```

`stepType` es uno de `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED` o
`RECYCLED`. `dataDigest` es `sha256` del JWT tal como se recibió.

### Permisos

Hay tres tipos de cuenta:

- El admin (`DEFAULT_ADMIN_ROLE`) es quien despliega el contrato. Puede dar de alta y de baja
  empresas (`setCompany`) y emisores de credenciales de confianza (`setIssuer`).
- Cada empresa tiene una cuenta con `RELAYER_ROLE`, asociada a su `companyId`. Solo puede anclar
  etapas con su propio `companyId`. La plataforma (la propia API) es una empresa más, y es la que
  registra los reciclajes.
- Los ciudadanos no tienen permisos. Su dirección solo recibe los tokens.

Hay que distinguir la cuenta con la que una empresa envía transacciones de la clave con la que firma
sus credenciales. La segunda no la tiene la API. `anchorDppSigned` recupera el firmante con
`ecrecover` y exige que sea un emisor de confianza. Así, aunque alguien tomara el control de la API,
no podría anclar credenciales inventadas.

### Funciones

| Función | Quién la puede llamar | Qué hace |
|---|---|---|
| `setIssuer(issuer, trusted)` | admin | Autoriza o revoca un emisor |
| `setCompany(companyId, account, enabled)` | admin | Asocia o desasocia una cuenta a una empresa y le da o quita `RELAYER_ROLE` |
| `anchorDppSigned(dppKey, version, credentialDigest, companyId, stepType, signingHash, v, r, s)` | empresa | Registra una etapa verificando la firma del emisor. Es la que usa la API |
| `anchorDpp(dppKey, version, companyId, stepType, dataDigest)` | empresa | Igual, sin verificar la firma en el contrato. La API no la usa |
| `recordRecycling(dppKey, citizen, amount)` | empresa (la plataforma) | Marca el envase como reciclado y emite `amount` ECO al ciudadano |
| `getAnchor(dppKey, version)` | cualquiera | Hash de una etapa |
| `getSteps(dppKey)` | cualquiera | Historial completo del envase |
| `recycled(dppKey)`, `balanceOf(address)` | cualquiera | Si ya se ha reciclado y saldo de ECO |

Cada cambio emite un evento (`DppAnchored`, `Recycled`, `IssuerSet`, `CompanySet`). Así queda un
historial que se puede consultar desde fuera del contrato.

El contrato rechaza anclar dos veces la misma etapa (`already anchored`), escribir con el `companyId`
de otra empresa (`company mismatch`), una firma que no es de un emisor de confianza
(`untrusted signer`), reciclar dos veces el mismo envase (`already recycled`), hashes vacíos y la
dirección cero. Hay cosas que no comprueba, y las controla la API: el orden y el significado de las
etapas, que exista una etapa antes del reciclaje y cuántos tokens corresponden a cada material.

## La red

Usamos una red privada en lugar de la red de pruebas de Hardhat. Así tenemos consenso real entre
varios nodos, la cadena se conserva entre reinicios y solo pueden escribir nuestras cuentas. Es el
mismo modelo que usan los consorcios blockchain entre empresas, como Alastria o EBSI.

- Cinco nodos Besu 26.10.2. Cuatro son validadores: producen y votan los bloques. El quinto es el
  nodo RPC: no vota, y es el único con el que hablan la API y los scripts.
- Consenso QBFT, con un bloque cada 2 segundos. Un bloque es válido cuando lo aceptan 3 de los
  4 validadores. Por eso la red sigue funcionando con un validador caído y se para (sin corromperse)
  con dos. Un bloque aceptado ya no se revierte, así que una transacción incluida en un bloque está
  confirmada.
- La lista de validadores se puede cambiar por votación entre ellos (`network/qbft.sh`).
- Permisos: solo se aceptan conexiones de nuestros nodos y transacciones de nuestras cuentas (admin,
  plataforma y empresas). Cualquier otra cuenta recibe `Sender account not authorized to send
  transactions`. Leer sí es libre.
- El gas es gratis: precio 0 en la red y en Hardhat. El gas se sigue contando, pero no se paga.
- Todo sale del genesis (`network/qbftConfigFile.json`, del que `network/generate.sh` genera
  `network/data/genesis.json`), que define el chainId, los validadores iniciales y las reglas.

Puertos en la máquina donde corre la red:

| Nodo | JSON-RPC | Métricas |
|---|---|---|
| rpcnode | 127.0.0.1:8545, y en la VM2 también 172.16.4.60:8545 | 9549 |
| validator1 a validator4 | 127.0.0.1:8546 a 8549 (administración) | 9545 a 9548 |

Los nodos solo aceptan peticiones dirigidas a `localhost`, `127.0.0.1`, su propio nombre o
`172.16.4.60` (`--host-allowlist` en `network/besu-node.sh`). Con otro host, el nodo responde 403.

`network/data/` se genera la primera vez y contiene las claves privadas de los nodos y las cuentas.
No se sube al repositorio. Si se pierde, hay que crear una red nueva y volver a desplegar.

## Ejecutarlo en local

Hace falta Docker (o Podman) con Compose, y `jq`, `curl` y `openssl`. Con Docker no hace falta nada
más: el contrato se despliega desde un contenedor `node:22`. Sin Docker también funciona
(`ecochain.sh up --local`), pero entonces hay que tener instalados Besu 26.10.2, Java 21 y
Node.js 22 o superior, que es con lo que se despliega el contrato.

```bash
pt5-blockchain/ecochain.sh up
```

La primera vez tarda unos minutos. Genera las claves y el genesis, arranca los cinco nodos, despliega
el contrato, da de alta las empresas de `config/entities.json` y escribe la configuración para la API
en `network/data/api.env`. Se puede volver a ejecutar en cualquier momento: lo que ya está hecho se
salta.

Otros comandos de `ecochain.sh`:

```
status                     estado de los nodos y dirección del contrato
check                      chainId, validadores, ritmo de bloques y permisos
down                       para la red (la cadena se conserva)
reset                      borra la cadena; el siguiente up vuelve a desplegar el contrato
demo                       crea ciudadanos con ECO y envases con historial
reward 0x<wallet> [n]      da n ECO a una wallet
stop-node / start-node validatorN
logs [nodo]
```

Para levantar la API conectada a la red, desde la raíz del repositorio:

```bash
docker compose -f pt2-dpp-api/backend/docker-compose.yml -f pt5-blockchain/network/api.compose.yml up --build
```

`api.compose.yml` une el contenedor de la API a la red de Docker de los nodos y le pasa `api.env`.
Sin esto, la API funciona igual, pero todo lo de la blockchain se queda en `PENDING`.

Si se borra la base de datos de la API, hay que borrar también la cadena (`ecochain.sh reset` y
`up`). Si no, los envases de ejemplo ya estarán anclados y reciclados de la vez anterior.

### Pruebas

```bash
cd pt5-blockchain
npm install
npm test                                  # tests del contrato, en la red en memoria de Hardhat
./ecochain.sh check                       # estado de la red
npm run interact:ecochain                 # ancla un DPP firmado y registra un reciclaje en la red
python clients/python/smoke_test.py       # el gateway de la API contra la red (necesita web3)
```

Los tests del contrato comprueban el anclaje con una o varias empresas, que no se pueda repetir una
etapa, los permisos, la verificación de una firma ES256K real y que un envase solo cobre una vez. El
smoke test recorre el ciclo de vida completo con los JWT de ejemplo de PT2, incluidos los reintentos.

## Despliegue en la VM2

En la VM2 la red corre en contenedores de Podman, junto a la API, la base de datos y la web app. La
red no la despliega el CI: se levanta una vez a mano, con el mismo usuario que ejecuta la API (sin
`sudo`):

```bash
cd /opt/ecochain/pt5-blockchain
./ecochain.sh up
```

Para que vuelva a arrancar sola cuando se reinicia la VM (Podman sin root), hay que hacer esto una vez:

```bash
sudo loginctl enable-linger $USER
systemctl --user enable --now podman-restart.service
```

La API que despliega el CI (`docker-compose.yml` de la raíz y `scripts/deploy.sh`) no está en la red
de Docker de los nodos. Llega al nodo RPC por la IP de la VM. Para conectarla, las variables de
`network/data/api.env` se copian en `/opt/ecochain/.env.production`, sin comillas, cambiando la URL:

```
ECOCHAIN_RPC_URL=http://172.16.4.60:8545
ECOCHAIN_CHAIN_ID=202611
ECOCHAIN_CONTRACT_ADDRESS=0x...
ECOCHAIN_ADMIN_KEY=0x...
ECOCHAIN_PLATFORM_KEY=0x...
ECOCHAIN_RELAYER_KEYS=0x...,0x...
```

Después hay que reiniciar la API. Son claves privadas: solo deben estar en la VM. Después de un
`reset`, la dirección del contrato cambia y hay que actualizarla.

En una máquina que no tenga la IP 172.16.4.60 (por ejemplo, un portátil), Docker no puede publicar
el puerto en esa dirección. Se cambia en `network/.env`, que no se versiona:

```
RPC_LAN_BIND=127.0.0.1:18545
BESU_RESTART=no            # opcional: que la red no arranque sola al encender el portátil
```

Para hacer una copia de seguridad, se para la red y se guardan `network/data/` y `deployments/`:

```bash
./ecochain.sh down && tar czf ~/ecochain-$(date +%F).tgz network/data deployments && ./ecochain.sh up
```

Problemas que nos hemos encontrado:

- La red no produce bloques y los logs dicen `Permission denied` en `network/data/`: se ejecutó alguna
  vez con `sudo`. Se arregla con `sudo chown -R $USER: network/data` y volviendo a hacer `up`.
- `Requested range exceeds maximum RPC range limit` en la API: los nodos se arrancaron con una
  versión anterior de `besu-node.sh`. Besu limita por defecto las búsquedas de eventos a 5000 bloques,
  y el gateway las hace desde el bloque 0 cuando reintenta una operación ya hecha. Hay que hacer
  `git pull` y luego `./ecochain.sh down && ./ecochain.sh up`.
- La API da `HTTPError` 403 al conectar: la URL usa un host que no está en `--host-allowlist`.

## Demo

Con la red levantada, `./ecochain.sh demo` deja la cadena con contenido para enseñar: cinco
ciudadanos con entre 8 y 27 ECO, y nueve envases con historial (Hacendado los emite y los envía,
Cal Jordi los recibe y los vende, y siete se reciclan). Las direcciones quedan en
`deployments/demo.json`. Se puede repetir sin duplicar nada.

Para enseñar la tolerancia a fallos se para un validador con `./ecochain.sh stop-node validator4`:
la red sigue produciendo bloques con tres. Si se paran dos, se detiene. Al volver a arrancar uno se
recupera sola, aunque puede tardar hasta un minuto.

## Limitaciones

- Lo que se escribe en la cadena es visible para cualquiera que pueda leer del nodo. Por eso solo se
  guardan hashes y direcciones, nunca datos personales.
- La blockchain demuestra que una credencial no ha cambiado desde que se ancló, no que su contenido
  fuera cierto.
- Cualquier cuenta con `RELAYER_ROLE` podría emitir la cantidad de ECO que quisiera. En la práctica
  solo nuestras cuentas pueden enviar transacciones, pero lo correcto sería fijar la recompensa por
  material dentro del contrato y limitar quién puede emitir.
- Los cinco nodos corren en la misma VM. El consenso es real, pero si cae la máquina cae la red.
  Repartirlos entre VMs solo ayuda si cada validador va en una máquina distinta (cuatro VMs): con dos
  validadores en la misma, perder esa máquina ya para la red.
