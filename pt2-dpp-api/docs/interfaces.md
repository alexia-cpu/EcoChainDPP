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
  "sessionId": "33333333-3333-4333-8333-333333333333",
  "productId": "https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12",
  "classification": {
    "packagingType": "PET_BOTTLE_CLEAR",
    "confidence": 0.93,
    "modelVersion": "v1"
  }
}
```

- `productId`: el contenido del QR **tal cual**, sin recortar.
- `packagingType`: una de las clases acordadas con PT1 (lista provisional en `schemas/dpp.schema.json`).
- `confidence`: entre 0 y 1. Por debajo de 0.80 se rechaza.

La respuesta es `201` con `result: ACCEPTED` o `REJECTED` + `reasons`. **El ML informa y la API decide.**

**Comparación:** la API compara `classification.packagingType` con `characteristics.packagingType` del DPP (igualdad exacta).

**Idea para el futuro (si el modelo solo reconoce el material):** mantener `packagingType` en el DPP y que la API tenga una tabla
de traducción tipo → material (`PET_BOTTLE_CLEAR → PET`, `ALUMINIUM_CAN → ALUMINIUM`, `GLASS_BOTTLE → GLASS`…).
Si el ML devuelve un material, se compara con la traducción. Así no cambian los DPP ni el modelo de datos, solo la comparación.

---

## 2. API (PT2) → Blockchain (PT5) — 📝 propuesta para revisar con Lucas

La API llama al smart contract con **una cuenta del backend** (que paga el gas; su clave va en un Secret de Kubernetes). Red: **Sepolia** (chainId 11155111).

Cada envase se identifica en el contrato con `dppKey = keccak256(productId)` (`bytes32`).

| Función del contrato | Cuándo la llama la API | Qué hace |
|---|---|---|
| `anchorDpp(bytes32 dppKey, uint16 version, bytes32 credentialDigest)` | Al registrar un DPP o una nueva versión | Guarda la huella de esa versión del DPP |
| `recordEvent(bytes32 dppKey, uint8 eventType)` | Al registrar un evento del ciclo de vida *(opcional)* | Deja constancia del cambio de estado |
| `recordRecycling(bytes32 dppKey, address citizen, uint256 amount)` | Al aceptar un depósito | Marca el envase como reciclado y emite los tokens al ciudadano. **Revierte si ya estaba reciclado** |
| `getAnchor(bytes32 dppKey, uint16 version) → bytes32` *(view)* | Al verificar un DPP | Devuelve la huella guardada, para compararla |
| `balanceOf(address) → uint256` *(view)* | Al mostrar el perfil | Saldo de tokens del ciudadano |

**Eventos que emite el contrato:** `DppAnchored(dppKey, version, digest)` y `Recycled(dppKey, citizen, amount)`.

**Confirmación:** la API envía la transacción y responde enseguida con `reward.status = PENDING`. Cuando la transacción se confirma, guarda el `txHash` y pasa a `CONFIRMED` (o `FAILED`).

**Verificación de la firma on-chain (opcional):** el contrato puede comprobar quién firmó un DPP con
`ecrecover(sha256(signingInput), v, r, s)`. La API le pasa `r` y `s` (sacados de la firma del JWT) y también `v`, que calcula ella misma, para que el contrato no tenga que probar 27 y 28.

### A decidir con Lucas
- ¿Nombres y parámetros de las funciones OK?
- ¿`recordEvent` en el prototipo o solo anclaje + reciclaje?
- ¿Cuántos tokens por depósito? (en los ejemplos: 10)
- ¿Token ERC-20 propio?
