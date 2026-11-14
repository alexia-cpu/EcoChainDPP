# Plan de seguridad inicial (PT6)

Alcance de esta semana: **planificar** el módulo de validación de firmas digitales y los mecanismos
de autenticación de la API. La implementación va con la de la API (a partir del 27/10).

Hay dos problemas distintos que no hay que confundir:

| | Pregunta que responde | Mecanismo |
|---|---|---|
| **Autenticación de usuarios** | ¿Quién está llamando a la API y qué puede hacer? | Login + JWT de sesión + roles |
| **Validación de credenciales** (DPP y eventos DTE) | ¿Este pasaporte o evento es auténtico y no se ha modificado? | Firma digital de la credencial (ES256K + did:web) |

---

## 1. Módulo de validación de firmas digitales

**Estado:** el núcleo está implementado y probado en `tools/dpp_vc.py`: `verify_vc_jwt()` para DPP
y `verify_dte_jwt()` para eventos (DTE). Las dos están integradas en la API: la de DPP al crear o versionar un pasaporte, y la de DTE en `POST /dpp/{id}/events`.

### 1.1 Esquema criptográfico

- **Formato:** Verifiable Credential (W3C VCDM 2.0) asegurada con JOSE → JWS compacto, `typ: vc+jwt` (lo exige UNTP).
- **Algoritmo:** `ES256K` = ECDSA sobre secp256k1 con SHA-256 (RFC 8812), firmas *low-S*.
  - Es la curva de Ethereum: PT5 puede verificar la misma firma on-chain con `ecrecover`. Lo hemos probado.
- **Identidad del firmante:** `did:web:api.ecochain.local:v1:entities:{entityId}`. El DID document (`GET /entities/{id}/did.json`) publica la clave pública y la dirección Ethereum asociada.
- **Quién firma qué:**
  - DPP → el fabricante.
  - Eventos de la cadena (envío, recepción, venta, reutilización) → la entidad que actúa.
  - Evento de reciclaje → la **plataforma** (`did:web:api.ecochain.local:v1:platform`, `GET /platform/did.json`), porque lo genera la API al validar el depósito. Su clave privada va en un Secret de Kubernetes.
- **Integridad a largo plazo:** `credentialDigest = sha256(JWT)` se ancla en la blockchain (PT5).

### 1.2 Pipeline de verificación

Se ejecuta en `POST /dpp`, `POST /dpp/{id}/versions`, `POST /dpp/{id}/verify`, `POST /dpp/{id}/events` y en cada depósito de reciclaje.
Los pasos 1-3 y 7 son iguales para DPP y eventos; los pasos 4-6 cambian según el tipo:

1. **Cabecera:** `alg = ES256K`, `typ = vc+jwt`, `kid` pertenece al DID del `issuer`.
2. **Resolución del DID:** clave pública de la entidad (en la API se lee de la tabla `entities`, sin petición HTTP). La clave debe estar en `assertionMethod`.
3. **Firma** ECDSA sobre `cabecera.payload`, *low-S* (`s ≤ n/2`): la firma `(r, n-s)` también cuadra y daría otro JWT, con otro digest, para el mismo contenido.
4. **Esquema:** el payload cumple `schemas/dpp.schema.json` (perfil UNTP).
5. **Emisor = fabricante:** el `issuer` es el fabricante declarado en `relatedParty` **y** la entidad del usuario autenticado (al registrar).
6. **Reglas de negocio:** las `massFraction` suman 1.
7. **Validez temporal:** `validFrom ≤ ahora < validUntil`.
8. **Fabricante activo** (lo hace la API con la BD).
9. *(Más adelante)* No revocada (Bitstring Status List de UNTP) y hash igual al anclado on-chain.

Para un **evento (DTE)**: esquema `schemas/dte.schema.json`, el emisor es la entidad del usuario autenticado,
el `epcList` contiene el envase, y alguno de los roles de la entidad permite ese evento.

Cualquier paso que falla → `400` con la lista de comprobaciones fallidas (`VerificationResult`).

### 1.3 Gestión de claves

- **La clave privada nunca llega a la API.** Cada entidad firma en su lado y solo registra la pública. La BD rechaza un JWK que contenga la parte privada (`CHECK ... NOT public_jwk ? 'd'`).
- **Claves de transacción de la blockchain** (PT5): en el contrato de Lucas, cada empresa tiene su propia cuenta on-chain, y la API envía las transacciones en su nombre y paga el gas. Las claves van en **Secrets de Kubernetes**, nunca en el repositorio ni en la imagen Docker, y se coordinan con PT3. Son: el admin del contrato, la cuenta de cada entidad (`entities.chain_account`) y la de la plataforma. Detalle en `docs/interfaces.md` §2.2.
  - **No son las claves de firma.** La cuenta de transacciones de una entidad es distinta de su clave de firma (la BD lo impide con `chain_account <> eth_address`). Si se comprometiera el backend, se podrían enviar transacciones, pero no inventarse credenciales: `anchorDppSigned` exige la firma de un emisor de confianza (`trustedIssuers`).
  - **Implementación (14/11):** la API lee esas claves de las variables `ECOCHAIN_ADMIN_KEY`, `ECOCHAIN_PLATFORM_KEY` y `ECOCHAIN_RELAYER_KEYS` (o del fichero `api.env` que genera `pt5-blockchain/ecochain.sh up`, con `ECOCHAIN_ENV_FILE`). En VM2 tienen que ir en `.env.production`, nunca en el repo ni en la imagen. Solo las usa `backend/app/blockchain.py`.
  - **Riesgo aceptado:** la API tiene la clave de admin del contrato, así que una API comprometida podría dar de alta un emisor falso (`setIssuer`) y anclar credenciales suyas, o acuñar ECO con `recordRecycling` (la cantidad la pone la API). Mitigación propuesta a PT5: valores de recompensa fijos en el contrato. En producción, el admin estaría en una cartera aparte (multifirma) y no en la API.
  - **Disponibilidad:** la blockchain nunca bloquea la API (patrón *outbox*, `docs/interfaces.md` §2.4). Lo que va a la cadena se apunta en `chain_jobs` en la misma transacción que el dato: no se pierde nada si la red cae, y no se duplica al reintentar (el gateway es idempotente).
- **Claves de demo** (`examples/demo-keys/`): solo para pruebas y marcadas como tales.
- **Rotación:** se registra una clave nueva como `#key-2` en el DID document. Las credenciales antiguas siguen siendo verificables con `#key-1`.

### 1.4 Integración en la API (implementación)

- `app/security/credentials.py` reutiliza `verify_vc_jwt()` y le pasa una función `resolve_did` que consulta `entities`. Una credencial con estructura hostil da `400`, nunca `500`.
- Se guarda el JWT **tal cual**. Nunca se vuelve a serializar, porque eso rompería la firma.
- Tests (`backend/tests/test_entities_dpp.py`): un caso por comprobación, con credenciales válidas, modificadas, de otra clave, caducadas y de un emisor que no es el fabricante.

---

## 2. Autenticación y autorización de la API

### 2.0 Quién usa la aplicación

Hay dos tipos de usuario principales, y la web app muestra pantallas distintas según el rol que viene en el token:

| Tipo de usuario | Cómo se crea | Qué hace |
|---|---|---|
| **Ciudadano** (persona que recicla) | Se registra él mismo (`POST /auth/register`) | Abre una sesión en el punto limpio, recicla, ve su historial y sus tokens |
| **Usuario de una entidad** (fabricante, logística, comercio, punto limpio) | Lo da de alta un ADMIN | Según los roles de su empresa: el fabricante crea y firma DPP, la logística y el comercio registran eventos, el punto limpio registra depósitos |
| **Administrador** | Interno | Da de alta empresas y les asigna roles |

**Una empresa puede tener varias funciones** (por ejemplo, un fabricante que también distribuye sus envases tiene
`roles: [MANUFACTURER, LOGISTICS]`). Sus usuarios tienen los permisos de **todos** esos roles. El ADMIN puede añadir
o quitar roles con `PATCH /entities/{id}`.

### 2.1 Mecanismo

| Elemento | Decisión |
|---|---|
| Credenciales de usuario | Email + contraseña. Hash **argon2id** (librería `argon2-cffi`) |
| Token de acceso | **JWT** firmado por el servidor (HS256 con secreto en un Secret de K8s), validez **15 min** |
| Claims del token | `sub` (userId), `roles` (lista: `[CITIZEN]`, los de la entidad, o `[ADMIN]`), `entityId` (si aplica), `iat`, `exp`, `jti` |
| Renovación | *Refresh token* opaco y aleatorio, validez 7 días, **rotación** en cada uso. En la BD solo se guarda su sha256 (`refresh_tokens`); si se reutiliza uno ya rotado, se revocan todos los del usuario |
| Transporte | Solo **HTTPS** (TLS termina en el Ingress de Kubernetes, con PT3) |
| Fuerza bruta | Límite de intentos en `/auth/login` (p. ej. 5/min por IP y por email) → `429` |
| IP real detrás de un proxy | La API solo acepta `X-Forwarded-For` de los proxies de `FORWARDED_ALLOW_IPS` (uvicorn), leyendo de derecha a izquierda; de cualquier otro origen, la ignora. Así el límite por IP no se comparte entre todos los usuarios del proxy, y un cliente no puede inventarse una IP para saltárselo. `*` no se acepta |
| Entidades | Las cuentas de entidades (fabricante, punto limpio…) las crea un ADMIN. El registro público solo crea ciudadanos |

### 2.2 Autorización: rol + propiedad

Dos comprobaciones en cada petición:

1. **Rol:** **alguno** de los roles del token permite la operación (tabla siguiente).
2. **Propiedad:** el recurso pertenece al usuario o a su entidad. Si no, la API responde **`404`** (no `403`), para no revelar que el recurso existe. Así se evita IDOR, que es el requisito de la propuesta de que "un usuario no pueda acceder a los datos de otro".

Los endpoints `/users/me/*` nunca reciben un id de usuario por parámetro: siempre se usa el del token.

### 2.3 Matriz de permisos

✅ permitido · 🔒 solo si es el propietario · — no permitido · 🌐 público (sin token)

Una entidad con varios roles suma las columnas de cada uno.

| Endpoint | CITIZEN | MANUFACTURER | LOGISTICS / RETAILER | RECYCLING_POINT | ADMIN |
|---|---|---|---|---|---|
| `POST /auth/register`, `/auth/login`, `/auth/refresh` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `GET/PATCH /users/me` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `GET /users/me/deposits` | ✅ | — | — | — | — |
| `POST /entities` | — | — | — | — | ✅ |
| `PATCH /entities/{id}` (roles, activar/desactivar) | — | — | — | — | ✅ |
| `GET /entities/{id}`, `GET /entities/{id}/did.json`, `GET /platform/did.json` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `POST /dpp` | — | ✅ (emisor = su entidad) | — | — | — |
| `GET /dpp` (listar) | — | 🔒 (sus DPP) | ✅ | ✅ | ✅ |
| `GET /dpp/{id}`, `/versions`, `/versions/{v}`, `/events` | 🌐 | 🌐 | 🌐 | 🌐 | 🌐 |
| `POST /dpp/{id}/versions` | — | 🔒 | — | — | — |
| `POST /dpp/{id}/verify` | — | — | — | ✅ | ✅ |
| `POST /dpp/{id}/events` (DTE firmado por su entidad) | — | 🔒 | ✅ | — | — |
| `POST /recycling/sessions` | ✅ | — | — | — | — |
| `DELETE /recycling/sessions/{id}` | 🔒 | — | — | — | — |
| `POST /recycling/deposits` | — | — | — | ✅ (en su punto) | — |
| `GET /recycling/deposits/{id}` | 🔒 | — | — | 🔒 | ✅ |

Los datos del DPP son **públicos a propósito**: el objetivo del pasaporte es la transparencia. No contienen datos personales (ver `docs/espr-mapping.md`).

---

## 3. Otras medidas previstas

- **Antifraude en el reciclaje:** un DPP por envase, validación cruzada DPP + ML, índice único en la BD (`one_accepted_deposit_per_dpp`) e `Idempotency-Key`.
- **Inmutabilidad en la BD:** las credenciales, sus versiones y los eventos no se pueden modificar ni borrar (triggers).
- **Roles también en la BD:** solo una entidad con rol `MANUFACTURER` puede ser fabricante de un DPP y solo una con `RECYCLING_POINT` puede tener sesiones de reciclaje (triggers). El emisor de un evento tiene que ser la entidad que actúa (o la plataforma, en el reciclaje).
- **Validación de entradas:** todos los cuerpos se validan contra el esquema OpenAPI (`additionalProperties: false`) y se limita el tamaño del cuerpo.
- **Errores:** formato RFC 9457 sin trazas internas ni SQL.
- **CORS:** solo los orígenes de `CORS_ALLOWED_ORIGINS` (la web app) pueden leer respuestas desde el navegador; sin la variable, ninguno. Lista explícita (`*` no se acepta), métodos y cabeceras limitados a los del contrato y sin `allow_credentials`: la sesión va en `Authorization: Bearer`, no en cookies, así que otra web no puede actuar en nombre del usuario. CORS no sustituye a la autenticación: solo controla qué páginas pueden leer las respuestas desde un navegador.
- **Wallets de los ciudadanos:** si el ciudadano no da su propia dirección al registrarse, la API genera un par de claves secp256k1 y **guarda solo la dirección**; la clave privada se descarta en el momento (`app/security/wallets.py`). Así la API no custodia claves de usuarios y no hay secretos de ciudadanos que robar. Limitación aceptada: los ECO de una wallet generada quedan registrados y visibles on-chain, pero no se pueden transferir. Si el ciudadano quiere usarlos, pone su propia wallet con `PATCH /users/me` (los siguientes ECO van ahí).
- **Recompensa según el DPP, no según el ML:** la cantidad de ECO depende del material del envase que dice su DPP firmado (`REWARD_BY_MATERIAL` en `config.py`), no de lo que diga la cámara. Como además el material del ML tiene que coincidir con el del DPP, no se puede subir la recompensa engañando al modelo.
- **Secretos:** nunca en el repo (`.gitignore`, revisión en CI con PT3).
- **Revisión del resto de servicios** (encargo del PT6): endpoints de inferencia (PT1) y de blockchain (PT5) no expuestos públicamente (solo dentro del clúster) y comunicación entre servicios autenticada.

## 4. Pendiente de decidir con el equipo

- **Sesión del ciudadano en el punto limpio (decidido el 09/11 para el prototipo):** el nodo usa una cuenta `RECYCLING_POINT`, no envía `sessionId` y la API usa la sesión abierta en ese punto. Si no hay exactamente una, `409` y no se registra nada: nunca se dan tokens a quien no toca. Limitaciones aceptadas: (1) solo un ciudadano a la vez por punto; (2) abrir una sesión no demuestra estar físicamente allí, así que alguien podría abrirla a distancia para llevarse la recompensa de otro o, abriendo una segunda, bloquear el punto hasta 5 min. Mejora prevista: que el ciudadano enseñe un QR de un solo uso que el punto escanee.
- **Quién firma los DPP y los eventos en la demo:** un script con la clave de demo de la entidad (`tools/dpp_vc.py issue`) o una pantalla en la web app de entidad (PT4) que firme en el navegador.
- **did:web y la blockchain:** si el DID document solo está en nuestro servidor y desaparece, ya no se podrían verificar las credenciales. El contrato de PT5 ya guarda las direcciones de los emisores de confianza (`trustedIssuers`) y la empresa de cada cuenta (`companyId = keccak256(DID)`). Falta vincular directamente cada DID con su dirección de firma (por ejemplo, `issuerOf(didHash)`); a hablar con PT5.
- **Revocación** (Bitstring Status List): después del prototipo.
