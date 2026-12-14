# Contratos de interfaz entre servicios

Formato exacto de los datos que se intercambian la API (PT2), el servicio de ML (PT1) y la blockchain (PT5).
**Estado a 14/12:** las dos interfaces están integradas en VM2 y se usaron en la demo del 27/11.

---

## 1. ML (PT1) → API (PT2) — ✅ integrado

Cada vez que se deposita un envase, la web app del punto limpio (sesión de PuntVerd, con el modelo de PT1 en el navegador) hace **una sola llamada**:

```
POST /recycling/deposits
Authorization: Bearer <token del punto limpio>
Idempotency-Key: <uuid nuevo por cada depósito>
Content-Type: application/json
```
```json
{
  "productId": "https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
  "classification": {
    "materialCategory": "plastic",
    "confidence": 0.93,
    "modelVersion": "v1"
  }
}
```

- **No se envía ningún id de sesión:** la API deduce el punto limpio del token y usa la sesión abierta en ese punto para saber de qué ciudadano es el envase. Si no hay exactamente una, responde `409` y no registra nada; el campo `code` dice el caso (`NO_OPEN_SESSION` o `MULTIPLE_OPEN_SESSIONS`).
- `productId`: el contenido del QR **tal cual**, sin recortar.
- `materialCategory`: la clase que devuelve el modelo de PT1, tal cual: `plastic`, `glass`, `cardboard`, `metal`, `battery` o `clothes`.
- `confidence`: entre 0 y 1. Por debajo de 0.80 se rechaza.

La respuesta es `201` con `result: ACCEPTED` o `REJECTED` + `reasons`. **El ML informa y la API decide.**

**Comparación:** el modelo de PT1 reconoce el **material**, no el tipo concreto de envase. Por eso el DPP mantiene su
`characteristics.packagingType` (no cambia ningún DPP firmado) y la API lo traduce a una categoría con esta tabla.
Si la categoría traducida es igual a `classification.materialCategory`, el tipo coincide; si no, `TYPE_MISMATCH`.

| `packagingType` (DPP) | Categoría esperada del ML |
|---|---|
| `PET_BOTTLE_CLEAR`, `PET_BOTTLE_COLORED`, `HDPE_BOTTLE` | `plastic` |
| `ALUMINIUM_CAN`, `STEEL_CAN` | `metal` |
| `GLASS_BOTTLE` | `glass` |
| `LIQUID_CARTON` (brik) | `cardboard` |
| `BATTERY` | `battery` |
| `CLOTHING` | `clothes` |
| `OTHER` | ninguna: siempre `TYPE_MISMATCH` |

- **Qué comprueba y qué no:** la API no decide a qué contenedor va cada cosa. Solo se asegura de que el objeto
  físico es del tipo que dice su DPP, es decir, que nadie ha quitado la etiqueta de un producto para ponérsela a otro.
- **Briks** (`LIQUID_CARTON`): se comparan con `cardboard`, que es lo que más se les parece visualmente.
- **Sin clase "Altres" (cerrado con PT1):** el modelo siempre elige una de sus clases, así que la única defensa ante
  un objeto que no es de ninguna es el umbral de confianza.
- **Limitación aceptada:** al comparar solo el material, la comprobación es menos estricta (p. ej., una bandeja de PET
  con el QR de una botella de PET pasaría). Siguen funcionando la firma, el antidoble reciclaje y que no se pueda
  pasar una lata por plástico.

---

## 2. API (PT2) → Blockchain (PT5) — ✅ integrado (VM2 + red Besu de VM3, desde el 20/11)

Contrato `EcoChainRegistry` de Lucas: `pt5-blockchain/contracts/EcoChainRegistry.sol`, ABI en
`pt5-blockchain/abi/EcoChainRegistry.json` y guía en `pt5-blockchain/README.md`.
Es un ERC-20 propio (`ECO`, 0 decimales) con un registro de etapas por producto.

**Red** (commit `da7323681` de Lucas): red privada **Besu QBFT**, chainId **202611**, que se levanta con
`pt5-blockchain/ecochain.sh up` (Docker). Despliega el contrato, da de alta las empresas de
`pt5-blockchain/config/entities.json` y deja la configuración de la API en `pt5-blockchain/network/data/api.env`
(**secreto**: contiene claves privadas; no se versiona). En la demo corre en VM3
(`172.16.4.60:8545`, solo red interna) y la API de VM2 la usa desde el 20/11, con las `ECOCHAIN_*` en su `.env.production`. Los DID documents (`alsoKnownAs`) usan `eip155:202611`, el chainId de esta red.

**Desde la API:** el gateway de Lucas (`pt5-blockchain/clients/python/ecochain_gateway.py`, `web3.py`), copiado sin
cambios en `backend/vendor/pt5/` porque la imagen Docker solo ve `pt2-dpp-api/`. Solo lo usa `backend/app/blockchain.py`.

### 2.1 Identificadores

| Dato | Valor |
|---|---|
| `dppKey` | `keccak256(productId)` (`bytes32`), donde `productId` es la URL del QR |
| `companyId` | `keccak256(DID de la entidad)` (`bytes32`). La plataforma: `keccak256("did:web:api.ecochain.local:v1:platform")` |
| `credentialDigest` | `sha256(JWT exacto)`, el mismo de `dpp_credentials` y `lifecycle_events` |
| `signingHash` | `sha256(cabecera.payload)` del JWT |
| `v`, `r`, `s` | `r` y `s` salen de la firma del JWT. `v` (27 o 28) lo calcula la API: el que recupera la dirección del emisor |

### 2.2 Cuentas (modelo de Lucas: una cuenta on-chain por empresa)

Hay que distinguir dos tipos de clave:

- **Clave de firma** de la entidad: firma sus DPP y DTE. La guarda la entidad y **nunca llega a la API**.
  Su dirección (`entities.eth_address`, la del DID document) se registra en el contrato como emisor de confianza (`setIssuer`).
- **Cuenta de transacciones** de la entidad (`entities.chain_account`): la cuenta de empresa del contrato
  (`setCompany`, rol `RELAYER_ROLE`). La usa el backend para enviar las transacciones de esa empresa
  y pagar el gas. Su clave va en la variable secreta `ECOCHAIN_RELAYER_KEYS` (en VM2, en `.env.production`).

| Cuenta | Quién la usa | Para qué |
|---|---|---|
| Admin del contrato (`DEFAULT_ADMIN_ROLE`) | La API, cuando un ADMIN crea, modifica o desactiva una entidad | `setCompany` y `setIssuer` |
| Cuenta de cada entidad | La API, en nombre de esa entidad | Anclar sus DPP y DTE |
| Cuenta de la plataforma | La API | Anclar el DTE de reciclaje y `recordRecycling` |

Al dar de alta una entidad: `setCompany(companyId, chain_account, true)` y `setIssuer(eth_address, true)`.
Al desactivarla: `setCompany(..., false)` y `setIssuer(eth_address, false)`.
La dirección de firma de la plataforma también se registra con `setIssuer`.

Aunque alguien comprometiera el backend, no podría inventarse credenciales: `anchorDppSigned` exige una firma de un emisor de confianza, y esas claves no están en la API.

### 2.3 Funciones que usa la API

| Función del contrato | Cuándo la llama la API | Cuenta |
|---|---|---|
| `anchorDppSigned(dppKey, version, credentialDigest, companyId, stepType, signingHash, v, r, s)` | Al registrar un DPP, una versión nueva o un DTE. El contrato recupera el firmante con `ecrecover` y exige que esté en `trustedIssuers` | La de la entidad que firma (en el reciclaje, la plataforma) |
| `recordRecycling(dppKey, citizen, amount)` | Al aceptar un depósito. `citizen` = `walletAddress` del ciudadano; `amount` según el material del DPP (pila 20, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3). **Revierte si ya estaba reciclado** | Plataforma |
| `getAnchor(dppKey, version) → bytes32` *(view)* | Al verificar un DPP (`onChainAnchorMatches`) | — |
| `getSteps(dppKey)` *(view)* | Para auditar el historial | — |
| `balanceOf(address) → uint256` *(view)* | `tokenBalance` del perfil | — |
| `setCompany`, `setIssuer` | Alta, cambio o baja de entidades | Admin |

`anchorDpp` (sin firma on-chain) no se usa: siempre se ancla con la firma.

**Eventos del contrato:** `DppAnchored(dppKey, version, companyId, stepType, digest, recordedBy)`, `Recycled(dppKey, citizen, amount)`,
`IssuerSet(issuer, trusted)` y `CompanySet(companyId, account, enabled)`.

### 2.4 Cola de transacciones (patrón *outbox*) y errores

La API **nunca espera a la blockchain**. Cada endpoint apunta lo que hay que enviar en la tabla `chain_jobs`
(`db/schema.sql`) **en la misma transacción** que el dato, y responde enseguida (`reward.status = PENDING`,
`anchorTxHash`/`txHash` a `null`). Un hilo de fondo (`blockchain.start_worker`) envía los trabajos en orden, uno a uno:

| Trabajo | Lo crea | Llamada al contrato |
|---|---|---|
| `REGISTER_ENTITY` / `DEACTIVATE_ENTITY` | `POST /entities`, `PATCH /entities/{id}` (`active`) | `setCompany` + `setIssuer` (admin); guarda `entities.chain_account` |
| `ANCHOR` | `POST /dpp`, `POST /dpp/{id}/versions`, `POST /dpp/{id}/events` y el DTE de reciclaje | `anchorDppSigned` |
| `RECORD_RECYCLING` | depósito `ACCEPTED` | `recordRecycling(dppKey, wallet, amount)` |

- **Etapas:** `version` del contrato = número de etapa del envase (1, 2, 3…), contando credenciales del DPP y
  eventos en orden; `stepType` = `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED` o `RECYCLED`.
- **Resultado:** se guarda el `txHash` (`dpp_credentials.anchor_tx_hash`, `lifecycle_events.tx_hash`,
  `deposits.reward_tx_hash`) y el trabajo pasa a `CONFIRMED`, o a `FAILED` si el contrato lo rechaza.
- **Red caída:** el trabajo se queda en `PENDING` y se reintenta cada `CHAIN_RETRY_INTERVAL` s (30); la API sigue
  respondiendo. Antes de cada tanda se llama a `health()` del gateway (comprueba chainId y contrato y elige la URL del nodo que responde).
- **Sin configuración** (`ECOCHAIN_*` vacías, como en los tests y el CI) los trabajos se acumulan y se envían cuando se configure.
  La migración `0006` mete en la cola lo que ya existía en la BD.
- **Lecturas en vivo:** `onChainAnchorMatches` (`/dpp/{id}/verify`, `getAnchor`) y `tokenBalance` (`/users/me`, `balanceOf`). Si la red no responde, `null`.

| Error del contrato | Qué hace la API |
|---|---|
| `already anchored` | El gateway lo trata como hecho si el digest coincide (reintento). Si es otro digest, `FAILED` |
| `already recycled` | Si el gateway devuelve la transacción original, `CONFIRMED`; si no, `FAILED`. La API ya lo comprueba antes (`ALREADY_RECYCLED`) |
| `untrusted signer`, `company mismatch`, `AccessControlUnauthorizedAccount` | `FAILED`. Error de configuración de la entidad on-chain |

> ⚠️ **La BD y la cadena se resetean juntas.** Si se borra la BD pero no la cadena, el mismo envase de ejemplo ya
> estará anclado con otro JWT y el reciclaje ya hecho (`FAILED` o recompensa para otra wallet).

**Probado el 14/11** en local, con la API directa (`ECOCHAIN_ENV_FILE`) y en Docker con
`pt5-blockchain/network/api.compose.yml`: DPP, 3 eventos y depósito → recompensa `CONFIRMED` en ~12 s, 4 eventos
anclados, `onChainAnchorMatches = true` y `tokenBalance = 5`. Con la red parada la API responde igual y los
trabajos se confirman al volver.

**En VM2 (desde el 20/11) y en la demo del 27/11:** anclas `CONFIRMED`, `verify` con `onChainAnchorMatches = true` y
recompensas `CONFIRMED`. Incidente del 26/11: los anclajes del DTE de reciclaje fallaban con `untrusted signer` porque la
dirección de la plataforma no estaba registrada como emisor (ver §2.5). Se arregló a mano en VM2 (`setIssuer` y reencolar
los trabajos) y la demo fue bien.

### 2.5 Temas con Lucas (estado a 14/12)

- ~~**`version` y `stepType`**~~: resuelto con su gateway (§2.4).
- ~~**Ciudadano sin wallet**~~: resuelto el 14/11. Todo ciudadano tiene wallet: la suya o una que genera la API al registrarse (solo la dirección).
- ~~**Red de la demo**~~: resuelto el 20/11. Besu corre en VM3 y la API de VM2 llega por la red interna.
- **Recompensa en el contrato (no aplicado):** `recordRecycling` sigue recibiendo `amount` y la API la calcula (`REWARD_BY_MATERIAL`). La propuesta era `recordRecycling(dppKey, citizen, uint8 material)` con los valores en el contrato. Queda como riesgo aceptado y trabajo futuro (`docs/seguridad.md` §6).
- ~~`network/generate.sh` no usaba Docker sin Besu instalado~~: arreglado por Lucas (usa `type -P besu`).
- **Sin arreglar en código:** el gateway solo cambia de URL del nodo en `health()` (la API lo llama antes de cada tanda, así que funciona). Y registra la plataforma como emisor (`setIssuer`) solo en el primer `_send` si `health()` no se ha llamado antes; como la API sí lo llama antes, el registro no se hace nunca (causa del `untrusted signer` del 26/11). En VM2 se hizo a mano; con una cadena nueva hay que repetirlo.
- El 13/12 Lucas simplificó el contrato (quitó `getStep`, `getLatestStep`, `signerOf` y `registeredCompanies`, que no usa la API) y actualizó él mismo la copia del ABI en `backend/vendor/pt5/`.
