# Contratos de interfaz entre servicios

Formato exacto de los datos que se intercambian la API (PT2), el servicio de ML (PT1) y la blockchain (PT5).
Para revisar y cerrar en la reunión del viernes.

---

## 1. ML (PT1) → API (PT2) — ✅ definido

Cada vez que se deposita un envase, el nodo del punto limpio hace **una sola llamada**:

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

## 2. API (PT2) → Blockchain (PT5) — 🟡 contrato hecho por Lucas, falta cerrar las etapas

Contrato `EcoChainRegistry` de Lucas: `pt5-blockchain/contracts/EcoChainRegistry.sol`, ABI en
`pt5-blockchain/abi/EcoChainRegistry.json` y guía en `pt5-blockchain/README.md`.
Es un ERC-20 propio (`ECO`, 0 decimales) con un registro de etapas por producto.

**Red:** Hardhat local (`http://127.0.0.1:8545`, chainId 31337) mientras se desarrolla; Sepolia
(chainId 11155111) más adelante. Pendiente decidir qué red se usa en la demo y dónde corre el nodo (con PT3).
Los DID documents publican la cuenta como `eip155:11155111:<address>`; si la demo es en otra red, hay que cambiar el chainId.

**Desde la API:** un `BlockchainGateway` en Python con `web3.py` y el ABI de Lucas. El resto de la API no llama a la blockchain directamente.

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
  y pagar el gas. Su clave va en un Secret de Kubernetes.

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

### 2.4 Confirmación y errores

La API envía la transacción y responde enseguida (`reward.status = PENDING`). Cuando se confirma, guarda el `txHash`
(`dpp_credentials.anchor_tx_hash`, `lifecycle_events.tx_hash`, `deposits`) y pasa a `CONFIRMED`, o a `FAILED` si revierte.

| Error del contrato | Qué hace la API |
|---|---|
| `already anchored` | En un reintento, si `getAnchor` devuelve el mismo digest, se da por anclado. Si no, `FAILED` y se revisa |
| `already recycled` | `FAILED`. No debería pasar: la API ya lo comprueba antes (`ALREADY_RECYCLED`) |
| `untrusted signer`, `company mismatch`, `AccessControlUnauthorizedAccount` | `FAILED`. Error de configuración de la entidad on-chain |

### 2.5 Pendiente con Lucas

- **`version` y `stepType`:** en el contrato, `version` es un contador de etapas que incluye versiones del DPP y eventos. En la API, la versión del DPP y los eventos van por separado. Propuesta: la API lleva un contador de etapas por envase, que se usa como `version`, y `stepType` = `DPP_ISSUED`, `DPP_VERSION`, `SHIPPED`, `RECEIVED`, `SOLD`, `REUSED`, `RECYCLED`.
- ~~**Ciudadano sin wallet**~~: resuelto el 14/11. Todo ciudadano tiene wallet: la suya o una que genera la API al registrarse (solo la dirección).
- **Red de la demo** y dónde corre el nodo.
