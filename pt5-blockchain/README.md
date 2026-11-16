# EcoChain DPP - Blockchain (PT5)

Este paquete contiene el smart contract que registra el ciclo de vida de un producto y emite la recompensa de reciclaje. El contrato se ejecuta en **nuestra propia red privada EVM** (Hyperledger Besu, consenso QBFT, 4 validadores + 1 nodo RPC, chainId `202611`), definida en [`network/`](network/). Hardhat se sigue usando como herramienta para compilar, testear y desplegar. Cómo funciona la red: [RED_PRIVADA.md](RED_PRIVADA.md).

La blockchain guarda una prueba verificable de cada etapa. Los datos completos del DPP y los datos ambientales deben permanecer en PT2 o en su base de datos; en el contrato se guarda su hash.

## 1. Guía rápida para PT2

Dos pasos: levantar la blockchain con un comando y llamar al gateway desde la API. No hay nada que
configurar: el gateway encuentra solo la red, el contrato y las claves.

### 1.1 Levantar la blockchain

Desde la raíz del repo (necesita Docker o Podman, o Besu 26.10.2 + Java 21; y `jq`, `curl`, `openssl`).
En la VM: [DESPLIEGUE_VM.md](DESPLIEGUE_VM.md).

```bash
pt5-blockchain/ecochain.sh up       # 1ª vez ~1 min: genera la red, la arranca y despliega el contrato
```

Se puede repetir siempre (lo que ya está se salta). `ecochain.sh status`, `down` (para, conserva la
cadena) y `reset` (borra la cadena; el siguiente `up` redespliega). Con Docker no hace falta nada más:
ni Besu, ni Java, ni Node (el despliegue corre en un contenedor). `up --docker` / `up --local` cambia
de modo. Deja la configuración de la API en
`pt5-blockchain/network/data/api.env` (secreto, no se versiona).

Para la demo: `ecochain.sh demo` (ciudadanos con ECO y envases con historial), `reward 0x<wallet> [n]`
(ECO a una wallet de la app), `check`, `stop-node`/`start-node validator4` y `logs`.

### 1.2 Llamar desde la API

Añadir `web3==8.0.0` a `backend/requirements.txt` (compatible con `eth-utils 6.0.0`) y:

```python
import sys
from pathlib import Path
# El gateway de PT5: en el contenedor (api.compose.yml) en /pt5; si no, en pt5-blockchain/ del repo
for pt5 in (Path("/pt5"), *(d / "pt5-blockchain" for d in Path(__file__).resolve().parents)):
    if (pt5 / "clients/python/ecochain_gateway.py").is_file():
        sys.path.insert(0, str(pt5 / "clients/python"))
        break
from ecochain_gateway import get_gateway, ChainUnavailable  # noqa: E402

chain = get_gateway()          # una instancia para toda la API; se configura sola

chain_account = chain.register_entity(entity_did, entity_eth_address)   # POST /entities → entities.chain_account
r = chain.anchor(product_id, version, jwt, issuer_did, "DPP_ISSUED")    # DPP, versión o DTE → anchor_tx_hash / tx_hash
r = chain.record_recycling(product_id, citizen_wallet, amount)          # depósito aceptado → reward_tx_hash
chain.anchor_matches(product_id, version, jwt)                          # onChainAnchorMatches: True / False / None
chain.balance_of(wallet)                                                # tokenBalance
```

- `version`: contador de etapas del envase (1, 2, 3…). `issuer_did`: quien firma el JWT (en el DTE
  de reciclaje, la plataforma). `stepType`: `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`,
  `SOLD`, `REUSED` o `RECYCLED`.
- El JWT, exacto como se guardó. El gateway calcula todos los hashes y la firma, y elige la cuenta
  de la empresa.
- La dirección de firma de la plataforma se registra sola desde `PLATFORM_PRIVATE_JWK`.

| Resultado | Qué hace la API |
|---|---|
| `r.status == "CONFIRMED"` | Guardar `r.tx_hash`. Reintentar algo ya anclado con el mismo JWT da `CONFIRMED` con el `tx_hash` original |
| `r.status == "FAILED"` | `r.reason` dice por qué (`already recycled`, `untrusted signer`, `company not registered: …`) |
| `wait=False` → `"PENDING"` | Responde enseguida; más tarde `chain.confirm(r.tx_hash)` |
| excepción `ChainUnavailable` | Red parada: dejar `PENDING` y reintentar |

**Si la API corre en Docker** (`backend/docker-compose.yml`), añadir el fichero de PT5, que la une a
la red de los nodos, le pasa `api.env` y monta el gateway en `/pt5`:

```bash
docker compose -f pt2-dpp-api/backend/docker-compose.yml -f pt5-blockchain/network/api.compose.yml up --build
```

Comprobar que todo funciona (el ciclo de vida de la demo con los JWT de `examples/`, la recompensa y
el alta de una entidad):

```bash
python pt5-blockchain/clients/python/smoke_test.py        # → "Todo correcto"
```

### 1.3 Cuentas y empresas

| Cuenta | `companyId` | Rol | La usa la API para |
|---|---|---|---|
| `admin` | — | `DEFAULT_ADMIN_ROLE` | `setCompany` / `setIssuer` (alta y baja de entidades) |
| `platform` | `keccak256("did:web:api.ecochain.local:v1:platform")` | `RELAYER_ROLE` | DTE de reciclaje y `recordRecycling` |
| `hacendado`, `caljordi`, `puntverd` | `keccak256(DID de la entidad)` | `RELAYER_ROLE` | anclar los DPP y DTE de esa entidad |
| `entity01` … `entity08` | libre hasta `register_entity` | — | entidades nuevas creadas por el ADMIN |

Las entidades de la demo (migraciones 0002–0004) y la plataforma ya quedan registradas al
desplegar, con sus emisores (claves de `pt2-dpp-api/examples/demo-keys/`). Solo las cuentas de `network/data/accounts/` pueden enviar transacciones (la red rechaza
las demás); por eso hay cuentas de reserva. Las claves están todas en `api.env`: `ECOCHAIN_ADMIN_KEY`,
`ECOCHAIN_PLATFORM_KEY` y `ECOCHAIN_RELAYER_KEYS`. Nunca al repositorio ni a la imagen Docker.

### 1.4 Validar el contrato

```bash
npm run compile && npm test        # 8 passing (red en memoria de Hardhat)
npm run network:check              # chainId, validadores, bloques y permisos de la red
npm run interact:ecochain          # demo en JS: ancla el DPP de ejemplo y acuña 10 ECO
```

## 2. Detalle del contrato (lo que hace el gateway por dentro)

Esta sección es de referencia: con el gateway no hace falta calcular nada de esto a mano.

### Identificador del producto

El backend calcula el identificador común del producto:

```text
dppKey = keccak256(productId)
```

Con ethers:

```js
const dppKey = ethers.keccak256(ethers.toUtf8Bytes(productId));
```

El `dppKey` debe ser siempre el mismo para todas las empresas y para todas las etapas del mismo producto.

### Identificador de empresa, versión y tipo de etapa

El contrato compara el `companyId` enviado con el ID asociado a la cuenta que envía la transacción.

```python
company_id = Web3.keccak(text=did)                      # did:web de la entidad (o de la plataforma)
step_type  = "SHIPPED".encode().ljust(32, b"\0")        # = ethers.encodeBytes32String("SHIPPED")
```

- `version`: contador de etapas **por envase** que lleva la API (1, 2, 3...), común a versiones del
  DPP y eventos. El contrato solo exige que no se repita.
- `stepType`: `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED` o `RECYCLED`,
  como `bytes32` (texto en ASCII rellenado con ceros).

No conviene cambiar el DID de una empresa una vez que ya ha escrito etapas: su `companyId` cambiaría.

### Hashes que debe calcular PT2

Para un JWT recibido:

```text
credentialDigest = sha256(JWT completo)
signingHash      = sha256(cabecera.payload)
```

El JWT debe conservarse exactamente como llegó, sin volver a serializarlo antes de calcular `credentialDigest`.

El contrato no recibe el JSON completo, el JWT completo ni los datos personales. `credentialDigest` o `dataDigest` funcionan como huella del contenido guardado fuera de la cadena.

### Registrar una etapa sin firma on-chain

Solo una cuenta con `RELAYER_ROLE` y empresa registrada puede hacerlo:

```js
const tx = await registry.connect(companyWallet).anchorDpp(
  dppKey,
  version,
  companyId,
  stepType,
  dataDigest
);
const receipt = await tx.wait();
```

Usar `anchorDpp` únicamente si PT2 ya ha validado completamente la credencial fuera de la cadena.

### Registrar una etapa con firma on-chain

Es la operación recomendada para el flujo normal:

```js
const tx = await registry.connect(companyWallet).anchorDppSigned(
  dppKey,
  version,
  credentialDigest,
  companyId,
  stepType,
  signingHash,
  v,
  r,
  s
);
const receipt = await tx.wait();
```

El contrato recupera el firmante mediante `ecrecover` y exige que esté en `trustedIssuers`. La cuenta de la empresa que envía la transacción debe corresponder al `companyId` indicado.

Después de confirmar la transacción, PT2 debe guardar:

```text
anchorTxHash
dppKey
version
companyId
stepType
credentialDigest
```

### Leer el historial

Para verificar una versión concreta:

```js
const digest = await registry.getAnchor(dppKey, version);
const step = await registry.getStep(dppKey, version);
```

Para obtener todas las etapas:

```js
const steps = await registry.getSteps(dppKey);
```

Para la vista final del ciudadano:

```js
const finalStep = await registry.getLatestStep(dppKey);
```

`getLatestStep` devuelve la última etapa en el orden en que fue registrada. La API debe decidir qué información mostrar al ciudadano.

### Registrar el reciclaje

Después de que la API acepte el depósito (con la clasificación que envía PT1):

```js
const tx = await registry.connect(platformWallet).recordRecycling(
  dppKey,
  citizenAddress,
  amount        // según el material (pila 20, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3)
);
const receipt = await tx.wait();
```

Después de confirmar:

```js
const balance = await registry.balanceOf(citizenAddress);
```

El contrato impide una segunda recompensa para el mismo `dppKey` mediante `recycled[dppKey]`. PT2 debe guardar `reward_tx_hash` y actualizar su estado de `PENDING` a `CONFIRMED` o `FAILED`.

### Flujo recomendado de PT2

1. Recibir el JWT y validar su estructura y firma con PT6.
2. Obtener `productId` y calcular `dppKey`.
3. Guardar el DPP y sus datos completos en la base de datos.
4. Calcular `credentialDigest` y `signingHash`.
5. Registrar la etapa con `anchorDppSigned`.
6. Guardar el hash de transacción después de recibir el recibo.
7. Recibir el depósito: el nodo del punto limpio (PT1) lo envía ya con su clasificación (`materialCategory`, `confidence`); la API no llama al ML.
8. Aplicar las reglas de negocio de PT2.
9. Si el depósito es válido, llamar a `recordRecycling`.
10. Guardar el hash de recompensa y devolver el resultado a PT4.

## 3. Modelo del contrato

### Producto y etapas

Un producto se identifica mediante `dppKey`. Cada etapa se identifica mediante:

```text
(dppKey, version)
```

La versión es un número de orden técnico. La información relevante está en `DppStep`:

```text
version    -> número de etapa
companyId  -> empresa responsable
stepType   -> fabricación, transporte, venta, reciclaje...
dataDigest -> hash de los datos detallados fuera de la cadena
recordedAt -> timestamp del bloque
recordedBy -> cuenta que envió la transacción
```

Ejemplo:

```text
(dppKey, 1) -> keccak256(DID Hacendado) / DPP_ISSUED
(dppKey, 2) -> keccak256(DID Hacendado) / SHIPPED
(dppKey, 3) -> keccak256(DID Cal Jordi) / SOLD
(dppKey, 4) -> keccak256(DID plataforma) / RECYCLED
```

El contrato impide repetir la misma versión, pero no obliga a usar versiones consecutivas. PT2 debe controlar el orden y el significado de las etapas.

### Empresas y permisos

El admin utiliza:

```solidity
setCompany(companyId, account, true)
```

Esto hace dos cosas:

1. asocia `account` con `companyId`;
2. concede `RELAYER_ROLE` a `account`.

Para revocar una cuenta:

```solidity
setCompany(companyId, account, false)
```

Una cuenta de empresa solo puede escribir si:

```text
companyIdOf[msg.sender] == companyId enviado
```

El admin también gestiona los emisores autorizados con:

```solidity
setIssuer(issuerAddress, true)
```

### Ciudadanos

Los ciudadanos no reciben `RELAYER_ROLE`. Su dirección solo se usa como destinataria de los tokens ECO.

La blockchain no puede ocultar lecturas. Aunque la API enseñe únicamente el resultado final, cualquier persona con acceso al nodo puede inspeccionar eventos, llamadas de lectura y datos públicos del contrato. Por eso:

- no se deben guardar datos personales ni información detallada en claro;
- `dataDigest` debe apuntar a datos protegidos fuera de la cadena;
- la API debe exponer al ciudadano únicamente el resumen o la etapa final;
- el contrato garantiza integridad, no privacidad.

## 4. Arquitectura del sistema

```text
PT1: imagen y clasificación
          |
          v
PT2: API, reglas de negocio y base de datos
          |\
          | \ calcula hashes y envía transacciones
          v  v
       PT6  EcoChainRegistry en la red Besu
       firma      |
                  | eventos y recibos
                  v
             PT2 guarda tx hashes
                  |
                  v
             PT4 muestra el resultado
```

PT5 no decide si un objeto es reciclable, no analiza imágenes y no guarda el DPP completo. PT2 coordina esas decisiones y PT5 conserva una prueba verificable de lo que el sistema decidió registrar.

## 5. Errores y comportamiento esperado

| Error | Significado |
| --- | --- |
| `already anchored` | La pareja `dppKey + version` ya existe |
| `company mismatch` | La cuenta intenta escribir con el ID de otra empresa |
| `untrusted signer` | El firmante no está autorizado o la firma no corresponde al hash |
| `already recycled` | Ya se emitió la recompensa para ese DPP |
| `AccessControlUnauthorizedAccount` | La cuenta no tiene el rol requerido |
| `empty digest` | Se ha enviado un hash vacío |
| `zero address` | La dirección del ciudadano no es válida |
| `step not found` | No existe esa versión para el DPP |

Las operaciones de blockchain pueden confirmarse después de un tiempo. PT2 debe guardar primero el estado `PENDING`, esperar el recibo y actualizarlo después.

## 6. Seguridad y limitaciones

- Las claves de Hardhat son públicas y solo sirven para pruebas locales.
- Nunca usar las claves de Hardhat ni una clave privada real en producción.
- Nunca subir `.env` ni claves privadas al repositorio.
- La cuenta admin puede registrar o revocar empresas y emisores.
- El contrato no obliga a anclar una etapa antes de registrar el reciclaje.
- El contrato no comprueba que las versiones sean consecutivas.
- El relayer puede enviar datos incorrectos si la API no valida el flujo.
- La blockchain demuestra que un registro no se ha modificado después de publicarse; no demuestra que el dato original fuese verdadero.
- Los datos detallados y personales deben mantenerse fuera de la cadena.
- `npm test` usa la red en memoria de Hardhat; la red Besu conserva la cadena entre reinicios.

## 7. Archivos importantes

| Archivo | Uso |
| --- | --- |
| `contracts/EcoChainRegistry.sol` | Contrato de etapas, empresas y recompensas |
| `network/` | Red privada Besu + QBFT: generación, arranque local, Docker, votación de validadores |
| `ecochain.sh` | **Un comando**: genera, arranca, despliega y deja `api.env` |
| `clients/python/ecochain_gateway.py` | **Cliente para la API (PT2)**: el `BlockchainGateway` |
| `network/api.compose.yml` | Une el contenedor de la API a la red y le pasa la configuración |
| `clients/python/smoke_test.py` | Prueba del flujo de la API contra la red |
| `network/data/api.env` | Configuración de la API para el despliegue actual (secreto, no versionado) |
| `config/entities.json` | Empresas de la demo: cuenta, DID y dirección de firma; cuentas de reserva |
| `scripts/deploy.js` | Despliegue y registro de empresas → `deployments/<red>.json` |
| `scripts/entities.js` | Registrar empresas/emisores en el contrato ya desplegado |
| `scripts/interact.js` | Demo: anclaje firmado, reciclaje y saldo |
| `scripts/check-network.js` | Comprobación de la red (validadores, bloques, permisos) |
| `abi/EcoChainRegistry.json` | ABI que debe consumir el backend |
| `test/EcoChainRegistry.test.js` | Tests de permisos y comportamiento |
| `deployments/ecochain.json` | Dirección desplegada, no versionada |
| `RED_PRIVADA.md` | Cómo funciona la red privada |
| `AMPLIACIONES.md` | Plan de ampliaciones de PT5 |
| `DESIGN.md` | Decisiones de diseño del contrato |

## 8. Comandos

```bash
nvm use
npm install
npm run compile
npm test                  # los tests usan la red en memoria de Hardhat (rápida y desechable)
```

Demo completa en la red privada:

```bash
npm run network:generate  # solo la primera vez
npm run network:start
npm run deploy:ecochain
npm run interact:ecochain
npm run network:stop
```

## 9. Documentación adicional

- [Red privada (Besu + QBFT)](RED_PRIVADA.md)
- [Ampliaciones previstas](AMPLIACIONES.md)
- [Diseño técnico](DESIGN.md)
- [Guía de implementación e integración](GUIA_IMPLEMENTACION.md)
- [Contrato](contracts/EcoChainRegistry.sol)
- [Tests](test/EcoChainRegistry.test.js)
