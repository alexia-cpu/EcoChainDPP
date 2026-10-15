# Plan de seguridad inicial (PT6)

Alcance de esta semana: **planificar** el módulo de validación de firmas digitales y los mecanismos
de autenticación de la API. La implementación va con la de la API (a partir del 27/10).

Hay dos problemas distintos que no hay que confundir:

| | Pregunta que responde | Mecanismo |
|---|---|---|
| **Autenticación de usuarios** | ¿Quién está llamando a la API y qué puede hacer? | Login + JWT de sesión + roles |
| **Validación de DPP** | ¿Este pasaporte es auténtico y no se ha modificado? | Firma digital de la credencial (ES256K + did:web) |

---

## 1. Módulo de validación de firmas digitales

**Estado:** el núcleo ya está implementado y probado en `tools/dpp_vc.py` (`verify_vc_jwt()`).
Falta integrarlo en la API.

### 1.1 Esquema criptográfico

- **Formato:** Verifiable Credential (W3C VCDM 2.0) asegurada con JOSE → JWS compacto, `typ: vc+jwt` (lo exige UNTP).
- **Algoritmo:** `ES256K` = ECDSA sobre secp256k1 con SHA-256 (RFC 8812), firmas *low-S*.
  - Es la curva de Ethereum: PT5 puede verificar la misma firma on-chain con `ecrecover`. Lo hemos probado.
- **Identidad del firmante:** `did:web:api.ecochain.local:v1:entities:{entityId}`. El DID document (`GET /entities/{id}/did.json`) publica la clave pública y la dirección Ethereum asociada.
- **Integridad a largo plazo:** `credentialDigest = sha256(JWT)` se ancla en la blockchain (PT5).

### 1.2 Pipeline de verificación

Se ejecuta en `POST /dpp`, `POST /dpp/{id}/versions`, `POST /dpp/{id}/verify` y en cada depósito de reciclaje.

1. **Cabecera:** `alg = ES256K`, `typ = vc+jwt`, `kid` pertenece al DID del `issuer`.
2. **Resolución del DID:** clave pública de la entidad (en la API se lee de la tabla `entities`, sin petición HTTP). La clave debe estar en `assertionMethod`.
3. **Firma** ECDSA sobre `cabecera.payload`.
4. **Esquema:** el payload cumple `schemas/dpp.schema.json` (perfil UNTP).
5. **Emisor = fabricante:** el `issuer` es el fabricante declarado en `relatedParty` **y** la entidad del usuario autenticado (al registrar).
6. **Reglas de negocio:** las `massFraction` suman 1.
7. **Validez temporal:** `validFrom ≤ ahora < validUntil`.
8. **Fabricante activo** (lo hace la API con la BD).
9. *(Más adelante)* No revocada (Bitstring Status List de UNTP) y hash igual al anclado on-chain.

Cualquier paso que falla → `400` con la lista de comprobaciones fallidas (`VerificationResult`).

### 1.3 Gestión de claves

- **La clave privada nunca llega a la API.** Cada entidad firma en su lado y solo registra la pública. La BD rechaza un JWK que contenga la parte privada (`CHECK ... NOT public_jwk ? 'd'`).
- **Clave del backend** (para pagar el gas en PT5): en un **Secret de Kubernetes**, nunca en el repositorio ni en la imagen Docker. Se coordina con PT3.
- **Claves de demo** (`examples/demo-keys/`): solo para pruebas y marcadas como tales.
- **Rotación:** se registra una clave nueva como `#key-2` en el DID document. Las credenciales antiguas siguen siendo verificables con `#key-1`.

### 1.4 Integración en la API (implementación)

- `app/security/credentials.py` reutiliza `verify_vc_jwt()` y le pasa una función `resolve_did` que consulta `entities` (con caché en memoria).
- Se guarda el JWT **tal cual**. Nunca se vuelve a serializar, porque eso rompería la firma.
- Tests (pytest): un caso por comprobación, con credenciales válidas, modificadas, de otra clave, caducadas y de un emisor que no es el fabricante.

---

## 2. Autenticación y autorización de la API

### 2.1 Mecanismo

| Elemento | Decisión |
|---|---|
| Credenciales de usuario | Email + contraseña. Hash **argon2id** (librería `argon2-cffi`) |
| Token de acceso | **JWT** firmado por el servidor (HS256 con secreto en un Secret de K8s), validez **15 min** |
| Claims del token | `sub` (userId), `role`, `entityId` (si aplica), `iat`, `exp`, `jti` |
| Renovación | *Refresh token* opaco y aleatorio, validez 7 días, **rotación** en cada uso. En la BD solo se guarda su sha256 (`refresh_tokens`); si se reutiliza uno ya rotado, se revocan todos los del usuario |
| Transporte | Solo **HTTPS** (TLS termina en el Ingress de Kubernetes, con PT3) |
| Fuerza bruta | Límite de intentos en `/auth/login` (p. ej. 5/min por IP y por email) → `429` |
| Entidades | Las cuentas de entidades (fabricante, punto limpio…) las crea un ADMIN. El registro público solo crea ciudadanos |

### 2.2 Autorización: rol + propiedad

Dos comprobaciones en cada petición:

1. **Rol:** el rol del token permite la operación (tabla siguiente).
2. **Propiedad:** el recurso pertenece al usuario o a su entidad. Si no, la API responde **`404`** (no `403`), para no revelar que el recurso existe. Así se evita IDOR, que es el requisito de la propuesta de que "un usuario no pueda acceder a los datos de otro".

Los endpoints `/users/me/*` nunca reciben un id de usuario por parámetro: siempre se usa el del token.

### 2.3 Matriz de permisos

✅ permitido · 🔒 solo si es el propietario · — no permitido · 🌐 público (sin token)

| Endpoint | CITIZEN | MANUFACTURER | LOGISTICS / RETAILER | RECYCLING_POINT | ADMIN |
|---|---|---|---|---|---|
| `POST /auth/register`, `/auth/login`, `/auth/refresh` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `GET/PATCH /users/me` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `GET /users/me/deposits` | ✅ | — | — | — | — |
| `POST /entities` | — | — | — | — | ✅ |
| `GET /entities/{id}`, `GET /entities/{id}/did.json` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `POST /dpp` | — | ✅ (emisor = su entidad) | — | — | — |
| `GET /dpp` (listar) | — | 🔒 (sus DPP) | ✅ | ✅ | ✅ |
| `GET /dpp/{id}`, `/versions`, `/versions/{v}`, `/events` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `POST /dpp/{id}/versions` | — | 🔒 | — | — | — |
| `POST /dpp/{id}/verify` | — | — | — | ✅ | ✅ |
| `POST /dpp/{id}/events` | — | 🔒 | ✅ | — | — |
| `POST /recycling/sessions` | ✅ | — | — | — | — |
| `DELETE /recycling/sessions/{id}` | 🔒 | — | — | — | — |
| `POST /recycling/deposits` | — | — | — | 🔒 (su sesión) | — |
| `GET /recycling/deposits/{id}` | 🔒 | — | — | 🔒 | ✅ |

Los datos del DPP son **públicos a propósito**: el objetivo del pasaporte es la transparencia. No contienen datos personales (ver `docs/espr-mapping.md`).

---

## 3. Otras medidas previstas

- **Antifraude en el reciclaje:** un DPP por envase, validación cruzada DPP + ML, índice único en la BD (`one_accepted_deposit_per_dpp`) e `Idempotency-Key`.
- **Inmutabilidad en la BD:** las credenciales, sus versiones y los eventos no se pueden modificar ni borrar (triggers).
- **Validación de entradas:** todos los cuerpos se validan contra el esquema OpenAPI (`additionalProperties: false`) y se limita el tamaño del cuerpo.
- **Errores:** formato RFC 9457 sin trazas internas ni SQL.
- **Secretos:** nunca en el repo (`.gitignore`, revisión en CI con PT3).
- **Revisión del resto de servicios** (encargo del PT6): endpoints de inferencia (PT1) y de blockchain (PT5) no expuestos públicamente (solo dentro del clúster) y comunicación entre servicios autenticada.

## 4. Pendiente de decidir con el equipo

- **Cómo se autentica el nodo del punto limpio** y cómo obtiene la sesión del ciudadano (paso 5 del diagrama de secuencia). Propuesta: el nodo usa una cuenta `RECYCLING_POINT`, no envía `sessionId` y la API usa la sesión abierta en ese punto.
- **Quién firma los DPP en la demo:** un script con la clave de demo del fabricante (`tools/dpp_vc.py issue`) o una pantalla en la app de entidad (PT4).
- **Revocación** (Bitstring Status List): después del prototipo.
