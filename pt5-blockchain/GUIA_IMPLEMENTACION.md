# Guía de implementación e integración de PT5

> **Aviso (14/11/2026):** la red ya no es Hardhat local sino nuestra red privada Besu + QBFT (`network/`, chainId `202611`). Los comandos `npm run node`, `deploy:local` e `interact:local` se han sustituido por `network:start`, `deploy:ecochain` e `interact:ecochain`; ver [RED_PRIVADA.md](RED_PRIVADA.md). Esta guía se reescribirá con el nuevo contrato (AMPLIACIONES.md §1). Ya **no** valen las cuentas `COMPANY_A`/`COMPANY_B` de abajo: `companyId = keccak256(DID)` y las empresas salen de `config/entities.json`; la referencia actual para PT2 es el [README §2](README.md#2-integración-del-backend).

Esta guía está dirigida al compañero que integra PT5 desde PT2. El README explica el proyecto completo; este documento se centra en qué necesita el backend, qué debe enviar y qué debe guardar.

## 1. Resultado que entrega PT5

PT5 entrega:

- contrato `EcoChainRegistry`;
- ABI en `abi/EcoChainRegistry.json`;
- red local Hardhat para desarrollo;
- deploy reproducible en `scripts/deploy-local.js`;
- demo de interacción en `scripts/interact-local.js`;
- registro de empresas por `companyId`;
- registro de etapas por `(dppKey, version)`;
- verificación opcional de firma mediante `anchorDppSigned`;
- token ERC-20 `ECO`;
- recompensa de reciclaje mediante `recordRecycling`;
- tests del contrato.

El contrato no contiene la API REST, la base de datos, el clasificador de imágenes ni la validación completa del DPP.

## 2. Arranque reproducible para desarrollo

Desde `pt5-blockchain/`:

```bash
nvm use
npm install
```

Terminal 1:

```bash
npm run node
```

Terminal 2:

```bash
npm run deploy:local
```

El deploy local utiliza las cuentas deterministas de Hardhat:

| Cuenta | Uso |
| --- | --- |
| cuenta 0 | admin |
| cuenta 1 | empresa `COMPANY_A` |
| cuenta 2 | empresa `COMPANY_B` |
| cuenta 3 | ciudadano de prueba |

La dirección del contrato y los IDs se guardan en:

```text
deployments/localhost.json
```

El JSON generado tiene esta forma:

```json
{
  "network": "localhost",
  "chainId": 31337,
  "contractAddress": "0x...",
  "admin": "0x...",
  "companies": {
    "COMPANY_A": { "id": "0x...", "account": "0x..." },
    "COMPANY_B": { "id": "0x...", "account": "0x..." }
  }
}
```

PT2 debe leer `contractAddress` y el `companyId` desde este fichero durante la demo, no fijar una dirección en el código.

Para probar el flujo completo:

```bash
npm run interact:local
```

Este comando registra una etapa con la empresa A y emite 10 ECO al ciudadano de prueba.

## 3. Configuración del gateway de PT2

El gateway necesita:

```text
RPC_URL=http://127.0.0.1:8545
CONTRACT_ADDRESS=deployments/localhost.json -> contractAddress
CONTRACT_ABI=abi/EcoChainRegistry.json
```

La wallet que firma la transacción debe ser una cuenta con `RELAYER_ROLE` y empresa asociada. En el deploy local:

```text
empresa A -> cuenta 1
empresa B -> cuenta 2
```

El admin puede registrar una nueva empresa con:

```solidity
setCompany(companyId, account, true)
```

El ciudadano no necesita ETH ni una wallet para solicitar el reciclaje. La wallet de empresa paga el gas y envía la transacción. La dirección del ciudadano solo recibe los ECO.

## 4. ABI y proveedor ethers

El ABI que debe importar PT2 es:

```text
abi/EcoChainRegistry.json
```

Como el fichero tiene formato de artefacto Hardhat, el ABI se encuentra en su propiedad `abi`. Ejemplo con ethers v6:

```js
const { ethers } = require("ethers");
const artifact = require("./abi/EcoChainRegistry.json");

const provider = new ethers.JsonRpcProvider(process.env.RPC_URL);
const companyWallet = new ethers.Wallet(
  process.env.COMPANY_PRIVATE_KEY,
  provider
);
const registry = new ethers.Contract(
  process.env.CONTRACT_ADDRESS,
  artifact.abi,
  companyWallet
);
```

En un despliegue compartido, la clave privada debe estar en un Secret y no en el repositorio.

## 5. Preparar una etapa

### 5.1 `dppKey`

El `productId` debe ser estable y común para todos los participantes:

```js
const dppKey = ethers.keccak256(ethers.toUtf8Bytes(productId));
```

No se debe calcular un `dppKey` distinto para cada empresa.

### 5.2 `companyId`

```js
const companyId = ethers.keccak256(ethers.toUtf8Bytes(did)); // did:web de la entidad
```

Es el mismo valor que calcula PT2 (`interfaces.md` §2.1). En el flujo real se debe usar el ID que PT2 tenga asociado a la empresa autenticada. No aceptar libremente un `companyId` enviado por el cliente móvil.

### 5.3 `stepType`

Ejemplo:

```js
const stepType = ethers.encodeBytes32String("SHIPPED");
```

Catálogo acordado con PT2:

```text
DPP_ISSUED
DPP_VERSION
SHIPPED
RECEIVED
SOLD
REUSED
RECYCLED
```

`version` es el contador de etapas por envase que lleva la API (versiones del DPP y eventos juntos).

### 5.4 `dataDigest`

Los datos detallados permanecen fuera de la cadena. PT2 calcula una huella determinista de esos datos y envía la huella:

```text
dataDigest = hash(datos completos de la etapa)
```

No guardar información personal, JWT completo o imagen en el contrato.

## 6. Registrar una etapa

### Opción recomendada: `anchorDppSigned`

Para un DPP firmado:

```text
credentialDigest = sha256(JWT completo)
signingHash = sha256(header.payload)
```

La llamada es:

```js
const tx = await registry.anchorDppSigned(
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

El contrato comprueba:

1. que la wallet tenga `RELAYER_ROLE`;
2. que la wallet pertenezca al `companyId` enviado;
3. que `ecrecover(signingHash, v, r, s)` devuelva una dirección válida;
4. que la dirección esté en `trustedIssuers`;
5. que el digest no esté vacío;
6. que `(dppKey, version)` no exista todavía.

La función devuelve un recibo de transacción, no un objeto DPP. PT2 debe guardar:

```text
anchor_tx_hash = receipt.hash
```

### Opción simple: `anchorDpp`

```js
const tx = await registry.anchorDpp(
  dppKey,
  version,
  companyId,
  stepType,
  dataDigest
);
const receipt = await tx.wait();
```

Usar esta opción solo si PT2 o PT6 ya verificaron la credencial fuera de la cadena. No realiza `ecrecover`.

## 7. Consultar etapas

### Una etapa

```js
const digest = await registry.getAnchor(dppKey, version);
const step = await registry.getStep(dppKey, version);
```

`step` contiene:

```text
version
companyId
stepType
dataDigest
recordedAt
recordedBy
```

### Todo el historial

```js
const steps = await registry.getSteps(dppKey);
```

Las etapas aparecen en el orden de registro. El contrato no garantiza por sí mismo que los números sean consecutivos.

### Última etapa

```js
const finalStep = await registry.getLatestStep(dppKey);
```

PT2 puede usar esta lectura para construir la vista final del ciudadano. El contrato no ofrece privacidad de lecturas: la API es la que debe decidir qué parte del historial devuelve.

## 8. Registrar reciclaje y recompensa

PT2 debe llamar a esta función solo después de aceptar el depósito:

```js
const tx = await registry.recordRecycling(
  dppKey,
  citizenAddress,
  10
);
const receipt = await tx.wait();
```

El contrato:

1. exige una cuenta con `RELAYER_ROLE`;
2. exige que `citizenAddress` no sea cero;
3. comprueba que `recycled[dppKey]` sea falso;
4. marca el producto como reciclado;
5. acuña `amount` ECO;
6. emite `Recycled`.

Consultar saldo:

```js
const balance = await registry.balanceOf(citizenAddress);
```

La demo usa 10 ECO, pero el contrato actual acepta el `amount` recibido. La política de recompensa debe fijarse en PT2 o, si se quiere que sea inmutable, modificarse el contrato para fijar 10.

## 9. Flujo completo recomendado

```text
POST /dpp
    -> PT2 valida el JWT con PT6
    -> PT2 guarda el JWT y calcula dppKey
    -> PT2 obtiene la empresa y version
    -> PT2 llama anchorDppSigned
    -> PT2 guarda anchor_tx_hash

POST /recycling/deposits
    -> PT1 (nodo del punto limpio) envía productId + materialCategory, confidence y modelVersion
    -> PT2 deduce la sesión del token del punto limpio (la API no llama al ML)
    -> PT2 comprueba DPP, clasificación y reglas
    -> PT2 comprueba que no esté reciclado
    -> PT2 crea reward_status = PENDING
    -> PT2 llama recordRecycling
    -> PT2 guarda reward_tx_hash
    -> PT2 espera confirmación
    -> PT2 actualiza reward_status = CONFIRMED
```

Si la transacción falla:

```text
reward_status = FAILED
```

PT2 debe evitar crear una segunda recompensa cuando el primer envío ya se confirmó pero la respuesta HTTP se perdió. El hash de transacción y la consulta de `recycled(dppKey)` sirven para recuperar ese estado.

## 10. Mapeo recomendado API - blockchain

| Dato de PT2 | Dato blockchain |
| --- | --- |
| `productId` | entrada para calcular `dppKey` |
| `credential_digest` | `credentialDigest` |
| `anchor_tx_hash` | hash de `anchorDppSigned` |
| `version` | `version` |
| `company_id` | `companyId` |
| `step_type` | `stepType` |
| datos completos de etapa | fuera de cadena; su hash es `dataDigest` |
| `reward_amount` | `amount` |
| `reward_tx_hash` | hash de `recordRecycling` |
| `reward_status` | estado mantenido por PT2 |
| `recycled` | `recycled(dppKey)` |
| saldo ECO | `balanceOf(citizenAddress)` |

## 11. Errores que debe traducir PT2

| Error del contrato | Tratamiento sugerido |
| --- | --- |
| `already anchored` | operación idempotente o conflicto de versión |
| `company mismatch` | error de autorización/configuración |
| `untrusted signer` | credencial rechazada |
| `already recycled` | depósito duplicado; no crear recompensa nueva |
| `AccessControlUnauthorizedAccount` | wallet sin rol |
| `empty digest` | error de datos antes de enviar |
| `zero address` | falta wallet/dirección de ciudadano válida |
| `step not found` | error de consulta |

## 12. Tests y comprobación antes de integrar

```bash
npm run compile
npm test
```

Para probar el entorno completo:

```bash
# Terminal 1
npm run node

# Terminal 2
npm run deploy:local
npm run interact:local
```

El estado validado actual es `8 passing`.

## 13. Trabajo futuro

No bloquea la integración local, pero queda pendiente decidir:

- despliegue en Sepolia y dirección pública del contrato;
- si habrá un único relayer backend o una wallet por empresa;
- registro de emisores basado en `didHash` con `registerIssuer`, `revokeIssuer` e `issuerOf`;
- recompensa pendiente para ciudadanos sin wallet;
- si el importe de recompensa será fijo en el contrato;
- índice o servicio de eventos para consultar historiales grandes;
- política definitiva de reintentos y confirmaciones.
