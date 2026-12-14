# Seguridad (PT6)

**Estado a 14/12:** las §1–§3 empezaron siendo el plan inicial (semana del 20/10) y están
implementadas en la API (`backend/`), salvo lo marcado como pendiente. La §4 recoge cómo se desplegó
la demo (VM2) y qué riesgos aceptamos. La §6 resume los riesgos aceptados, recogidos en el informe PT6
(`docs/informe-seguretat-pt6.pdf`).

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
  - Evento de reciclaje → la **plataforma** (`did:web:api.ecochain.local:v1:platform`, `GET /platform/did.json`), porque lo genera la API al validar el depósito. Su clave privada va en la variable secreta `PLATFORM_PRIVATE_JWK` (en VM2, en `.env.production`).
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
- **Claves de transacción de la blockchain** (PT5): en el contrato de Lucas, cada empresa tiene su propia cuenta on-chain, y la API envía las transacciones en su nombre y paga el gas. Las claves van en **variables de entorno secretas** (en VM2, en `.env.production`), nunca en el repositorio ni en la imagen Docker. Son: el admin del contrato, la cuenta de cada entidad (`entities.chain_account`) y la de la plataforma. Detalle en `docs/interfaces.md` §2.2.
  - **No son las claves de firma.** La cuenta de transacciones de una entidad es distinta de su clave de firma (la BD lo impide con `chain_account <> eth_address`). Si se comprometiera el backend, se podrían enviar transacciones, pero no inventarse credenciales: `anchorDppSigned` exige la firma de un emisor de confianza (`trustedIssuers`).
  - **Implementación (14/11):** la API lee esas claves de las variables `ECOCHAIN_ADMIN_KEY`, `ECOCHAIN_PLATFORM_KEY` y `ECOCHAIN_RELAYER_KEYS` (o del fichero `api.env` que genera `pt5-blockchain/ecochain.sh up`, con `ECOCHAIN_ENV_FILE`). En VM2 están en `.env.production` (desde el 20/11), nunca en el repo ni en la imagen. Solo las usa `backend/app/blockchain.py`.
  - **Riesgo aceptado:** la API tiene la clave de admin del contrato, así que una API comprometida podría dar de alta un emisor falso (`setIssuer`) y anclar credenciales suyas, o acuñar ECO con `recordRecycling` (la cantidad la pone la API). En producción, el admin estaría en una cartera aparte (multifirma) y no en la API.
  - **Mitigación propuesta a PT5 (14/11), no aplicada:** Lucas propuso fijar la recompensa en el contrato, para que una API comprometida no pueda acuñar lo que quiera. Nuestra contrapropuesta: una sola función `recordRecycling(dppKey, citizen, uint8 material)` con una tabla pública `REWARDS[6]`, y la API pasaría el material en lugar de la cantidad. El contrato final sigue recibiendo `amount`: queda como riesgo aceptado y trabajo futuro (§6).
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
| Token de acceso | **JWT** firmado por el servidor (HS256 con el secreto de la variable `JWT_SECRET`; en VM2, en `.env.production`), validez **15 min** |
| Claims del token | `sub` (userId), `roles` (lista: `[CITIZEN]`, los de la entidad, o `[ADMIN]`), `entityId` (si aplica), `iat`, `exp`, `jti` |
| Renovación | *Refresh token* opaco y aleatorio, validez 7 días, **rotación** en cada uso. En la BD solo se guarda su sha256 (`refresh_tokens`); si se reutiliza uno ya rotado, se revocan todos los del usuario |
| Transporte | Objetivo: solo **HTTPS**. En el prototipo no hay IP pública: HTTPS por el túnel de §4.1 |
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

## 3. Otras medidas

- **Antifraude en el reciclaje:** un DPP por envase, validación cruzada DPP + ML, índice único en la BD (`one_accepted_deposit_per_dpp`) e `Idempotency-Key`.
- **Clasificación en el dispositivo del punto limpio (acordado el 14/11):** el modelo de PT1 corre dentro de la web app, en el navegador del punto (sesión de PuntVerd), y es la web la que envía `POST /recycling/deposits`. Por tanto, el resultado del ML **lo pone el cliente** y podría falsificarse. Mitigación: solo una cuenta `RECYCLING_POINT` puede registrar depósitos (y solo en su punto), el material tiene que coincidir con el del **DPP firmado**, la recompensa sale del DPP y no del ML, y cada envase solo se puede reciclar una vez. Falsificar el ML solo sirve para reciclar un envase real del tipo que dice su DPP, y eso es lo que el sistema quiere premiar. Ventaja frente a un servicio de ML aparte: el token de la sesión no sale de la web app.
- **Fallo seguro sin la clave de la plataforma:** si falta `PLATFORM_PRIVATE_JWK`, la API no acepta depósitos (`503`), en lugar de registrar un reciclaje sin su DTE firmado. Ocurrió el 15/11 en local (`sudo` borraba la variable): el error fue visible y no se perdió ningún dato.
- **Inmutabilidad en la BD:** las credenciales, sus versiones y los eventos no se pueden modificar ni borrar (triggers). Protege frente a la API (aunque la comprometan) y frente a cualquier rol sin ser propietario de las tablas. El propietario sí puede desactivar un trigger, como en cualquier BD. Lo hemos hecho **una vez y de forma explícita**: la migración `0008` (18/11) sustituye los 12 DPP **de prueba** (ids fijos `3f0a6c1e-…`, y solo si llevan el dominio ficticio) por otros con el dominio público. Desactiva los triggers solo dentro de su transacción y los vuelve a activar; nunca toca DPP de otros fabricantes.
- **Dominio del QR (`ID_BASE_URL`, 18/11):** el QR (= `credentialSubject.id`) de un DPP nuevo tiene que ser exactamente `{ID_BASE_URL}/dpp/{itemNumber}`. Si no, `400`. La API no arranca si la URL no es `https://host[/ruta]` sin barra final. Así nadie puede registrar envases que apunten a otro dominio, por ejemplo una web falsa que imite la ficha del DPP. La BD solo comprueba la forma (`https://…/dpp/{dpp_id}`).
- **Roles también en la BD:** solo una entidad con rol `MANUFACTURER` puede ser fabricante de un DPP y solo una con `RECYCLING_POINT` puede tener sesiones de reciclaje (triggers). El emisor de un evento tiene que ser la entidad que actúa (o la plataforma, en el reciclaje).
- **Validación de entradas:** todos los cuerpos JSON se validan contra el esquema (campos desconocidos → `422`, `extra=forbid`) y los textos tienen longitud máxima. **Tamaño máximo del cuerpo** (`app/security/body_limit.py`, 16/11): 64 KB para JSON y 256 KB para las credenciales (`application/vc+jwt`, que el router lee por trozos y corta con un `400` explicativo). Por encima, `413` sin procesar la petición. Se mira el `Content-Length` (se rechaza sin leer nada) y también los bytes que llegan de verdad, porque con `Transfer-Encoding: chunked` no hay `Content-Length` y un cliente puede mentir en él. Cambiar el `Content-Type` no sirve para saltárselo. Sin este límite, FastAPI leería en memoria un cuerpo de cientos de MB antes de validarlo (denegación de servicio barata). Tests: `backend/tests/test_body_limit.py`.
- **Errores:** formato RFC 9457 sin trazas internas ni SQL.
- **CORS:** solo los orígenes de `CORS_ALLOWED_ORIGINS` (la web app) pueden leer respuestas desde el navegador; sin la variable, ninguno. Lista explícita (`*` no se acepta), métodos y cabeceras limitados a los del contrato y sin `allow_credentials`: la sesión va en `Authorization: Bearer`, no en cookies, así que otra web no puede actuar en nombre del usuario. CORS no sustituye a la autenticación: solo controla qué páginas pueden leer las respuestas desde un navegador.
- **Wallets de los ciudadanos:** si el ciudadano no da su propia dirección al registrarse, la API genera un par de claves secp256k1 y **guarda solo la dirección**; la clave privada se descarta en el momento (`app/security/wallets.py`). Así la API no custodia claves de usuarios y no hay secretos de ciudadanos que robar. Limitación aceptada: los ECO de una wallet generada quedan registrados y visibles on-chain, pero no se pueden transferir. Si el ciudadano quiere usarlos, pone su propia wallet con `PATCH /users/me` (los siguientes ECO van ahí).
- **Recompensa según el DPP, no según el ML:** la cantidad de ECO depende del material del envase que dice su DPP firmado (`REWARD_BY_MATERIAL` en `config.py`), no de lo que diga la cámara. Como además el material del ML tiene que coincidir con el del DPP, no se puede subir la recompensa engañando al modelo.
- **Secretos:** nunca en el repo. `.gitignore` excluye `.env` y `*.private.jwk` (salvo las claves de demo de `examples/demo-keys/`). En VM2 van en `.env.production`, fuera del repo; el CI despliega con una clave SSH guardada en los *Secrets* de GitHub. Trabajo futuro: un escáner de secretos en el CI (p. ej. gitleaks).
- **Revisión del resto de servicios** (encargo del PT6): ya no hay servicio de inferencia (PT1 corre en el navegador, ver arriba). El nodo de la blockchain (PT5) no debe ser accesible desde fuera: la API habla con él directamente, por la red interna.

---

## 4. Despliegue de la demo (VM2)

### 4.1 HTTPS: túnel saliente

- **Situación (16/11):** la FIB no puede dar IP pública ni dominio. VM2 solo tiene una redirección de puertos del NAT (`nattech.fib.upc.edu:40410` → `:8080`), sin HTTPS.
- **Por qué hace falta HTTPS:** el navegador del móvil no deja usar la cámara (`getUserMedia`) fuera de un origen seguro, y sin cámara el punto limpio no puede leer el QR ni clasificar. Además, sin TLS las contraseñas y los tokens viajarían en claro.
- **Solución (activa desde el 17/11):** **Tailscale Funnel** en VM2, en `https://alana.shark-caiman.ts.net`. VM2 abre la conexión hacia fuera, así que no hay que abrir puertos, y se obtiene un nombre fijo con certificado válido. Plan B descartado: el túnel rápido de Cloudflare (URL que cambia en cada reinicio). Se descartaron la VPN de la UPC y eduroam: no dan HTTPS y el público de la demo no tendría acceso. Lo montó PT3.
- **Arquitectura:** el túnel apunta a la web app (nginx), que reenvía `/v1/` al puente Go, y este a la API. La API sigue escuchando solo en `127.0.0.1:8000`. Como el navegador lo ve todo en el mismo origen, **no hace falta abrir CORS**.
- **Límite:** TLS termina en el agente de Tailscale de VM2; dentro de la máquina, el tráfico va en claro por la interfaz local. Lo aceptamos: no sale de VM2.

### 4.2 Qué cambia al exponer la API a Internet

Hasta ahora a VM2 solo se llegaba con la VPN de la UPC. Con el túnel, **cualquiera** puede llegar a la web app y, a través de ella, a la API. Antes de abrirlo:

- **Usuarios de demo:** sus contraseñas están en `backend/README.md` (repo privado), y entre ellos hay un **ADMIN**. Con la API expuesta, quien las conozca puede crear entidades o desactivar las existentes. Medida: abrir el túnel **solo durante la demo** y las pruebas, o cambiar la contraseña de La_Coordi en VM2.
- **Límite de login por IP:** con Podman sin root, la API ve todas las peticiones desde la pasarela (`10.89.0.17`), y todos los usuarios compartirían el límite de 5 intentos por minuto. Para que vea la IP real, la cadena nginx → puente tiene que conservar `X-Forwarded-For` (ya lo hace) y `FORWARDED_ALLOW_IPS` tiene que incluir la red del puente. Resultado: nginx pasa `X-Forwarded-For $remote_addr` y `FORWARDED_ALLOW_IPS=10.89.0.0/24`, así que una IP falsa no se cuela; pero con Podman sin root todos los clientes llegan con la misma IP interna, de modo que el límite **por IP** se comparte (el de por email funciona). Riesgo aceptado (§6).
- **Documentación interactiva:** FastAPI publica `/docs` y `/openapi.json`. No es secreto (el contrato está en el repo), pero tampoco está pensado para el público. A través de la web app solo se reenvía `/v1/`, así que no quedan expuestos.
- **Acceso a las VMs:** SSH como `alumne` con la contraseña por defecto de la asignatura, que es débil. Hoy solo se puede entrar con la VPN. Si se instala Tailscale, conviene cambiarla y entrar con clave SSH, y no activar Tailscale SSH.

### 4.3 Verificación tras cada despliegue

- `tools/smoke_vm2.py` comprueba la API desplegada: health, clave de la plataforma cargada, logins, que están los 12 DPP de demo y en qué estado, verificación de una firma y el flujo del punto limpio con un depósito **rechazado a propósito**, para no gastar ningún envase de la demo.
- **Resultado del 16/11 en VM2:** todo OK (imagen `294f8be`), aún sin blockchain: los trabajos se quedaron en la cola `chain_jobs` (patrón *outbox*) y la API funcionó igual.
- **Desde el 20/11** la API de VM2 usa la red Besu de VM3: la cola se vació (anclas `CONFIRMED`) y un depósito real dio 10 ECO `CONFIRMED`. Por el túnel: `python3 tools/smoke_vm2.py https://alana.shark-caiman.ts.net`.
- **Demo del 27/11:** flujo completo (fabricación → cadena → reciclaje → ECO) y ataques bloqueados: límite de login (`429`), DPP y DTE modificados, DTE de una entidad que no toca, escaneos erróneos, doble reciclaje y comprobación de hashes.

---

## 5. Decisiones con el equipo y temas abiertos

- **Sesión del ciudadano en el punto limpio (decidido el 09/11 para el prototipo):** el nodo usa una cuenta `RECYCLING_POINT`, no envía `sessionId` y la API usa la sesión abierta en ese punto. Si no hay exactamente una, `409` y no se registra nada: nunca se dan tokens a quien no toca. Limitaciones aceptadas: (1) solo un ciudadano a la vez por punto; (2) abrir una sesión no demuestra estar físicamente allí, así que alguien podría abrirla a distancia para llevarse la recompensa de otro o, abriendo una segunda, bloquear el punto hasta 5 min. Mejora prevista: que el ciudadano enseñe un QR de un solo uso que el punto escanee.
- **Quién firma los DPP y los eventos en la demo (decidido):** los scripts de `tools/` (`dpp_vc.py`, `demo_*.py`) con las claves de demo de cada entidad; la web app (`/register-dpp`, `/update-status`) solo sube el `.vc.jwt` ya firmado. Ninguna clave privada pasa por la web ni por la API.
- **did:web y la blockchain:** si el DID document solo está en nuestro servidor y desaparece, ya no se podrían verificar las credenciales. El contrato de PT5 ya guarda las direcciones de los emisores de confianza (`trustedIssuers`) y la empresa de cada cuenta (`companyId = keccak256(DID)`). Falta vincular directamente cada DID con su dirección de firma (por ejemplo, `issuerOf(didHash)`); a hablar con PT5.
- **Revocación** (Bitstring Status List): después del prototipo.

---

## 6. Riesgos aceptados en el prototipo (recogidos en el informe PT6)

| Riesgo | Por qué lo aceptamos | Mitigación actual / en producción |
|---|---|---|
| Sin HTTPS si el túnel no funciona | La FIB no da IP pública ni dominio | Túnel saliente (§4.1). En producción, TLS en el Ingress |
| API accesible desde Internet durante la demo, con usuarios de demo conocidos (incluido un ADMIN) | Hace falta para que el público pruebe la demo | Abrir el túnel solo en la demo; cambiar la contraseña del ADMIN en VM2 (§4.2) |
| Un ciudadano a la vez por punto; sesión abierta a distancia | Simplicidad del prototipo (§5) | `409` si hay más de una sesión. Futuro: QR de un solo uso que escanea el punto |
| Clasificación del ML hecha por el cliente (navegador del punto) | No hay servicio de inferencia | Validación contra el DPP firmado, rol `RECYCLING_POINT`, recompensa según el DPP (§3) |
| La API tiene la clave de admin del contrato y decide la cantidad de ECO | Una sola pieza envía todas las transacciones | Recompensa fija en el contrato (propuesta a PT5, no aplicada; §1.3). En producción, admin multifirma |
| Wallets generadas sin clave: sus ECO no se pueden transferir | La API no custodia claves de ciudadanos | El ciudadano puede poner su wallet con `PATCH /users/me` (§3) |
| Contraseña débil de las VMs | La da la asignatura; hoy solo se entra con la VPN | Cambiarla y usar clave SSH si VM2 queda expuesta (§4.2) |
| Límite de login compartido si no llega la IP real | Podman sin root oculta la IP del cliente | Cadena de `X-Forwarded-For` + `FORWARDED_ALLOW_IPS` (§4.2): con Podman sin root sigue compartido; el límite por email sí funciona |
| did:web depende de nuestro servidor | Prototipo sin dominio real | Vincular DID y dirección de firma en el contrato (§5) |
| El QR depende del nombre de Tailscale (`alana.shark-caiman.ts.net`) | La FIB no da dominio propio | Si cambia, los QR impresos solo funcionan dentro de la app. En producción, un dominio propio y estable (como GS1 Digital Link) |
| La migración `0008` borró DPP de prueba con los triggers desactivados | Cambiar el dominio de los envases de demo | Solo ids fijos de prueba; triggers reactivados en la misma transacción (§3) |
