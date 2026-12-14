# EcoChain DPP API (PT2 + PT6)

Implementación de la API REST definida en `../api/openapi.yaml`, con FastAPI + PostgreSQL.
Estado: `GET /health`, base de datos con migraciones, **autenticación** (issue 8, PT6), **entidades + DPP** (issue 9), **ciclo de vida** (issue 10), **reciclaje** (issue 11) y wallet del ciudadano con recompensa por material:

- `POST /v1/auth/register`, `/v1/auth/login`, `/v1/auth/refresh`, `GET/PATCH /v1/users/me`
- `POST /v1/entities`, `GET/PATCH /v1/entities/{id}` (el `PATCH`, solo ADMIN: nombre, roles, ubicación y activar/desactivar; el DID y la clave no se cambian), `GET /v1/entities/{id}/did.json`, `GET /v1/platform/did.json`
- `POST/GET /v1/dpp`, `GET /v1/dpp/{id}`, `POST/GET /v1/dpp/{id}/versions`, `GET /v1/dpp/{id}/versions/{v}`, `POST /v1/dpp/{id}/verify`
- `POST /v1/recycling/sessions`, `DELETE /v1/recycling/sessions/{id}`, `POST /v1/recycling/deposits`, `GET /v1/recycling/deposits/{id}`, `GET /v1/users/me/deposits`
- `GET /v1/dpp/{id}/events` (historial público) y `POST /v1/dpp/{id}/events` (eventos de la cadena de suministro: DTE firmados por la entidad que actúa, con la máquina de estados de `../README.md` §5)

Están las 24 operaciones del contrato (los números de issue son los de `../docs/issues-github.md`, no los de GitHub).

```
backend/
├── app/main.py          Aplicación FastAPI (GET /health; los endpoints van bajo /v1)
├── app/config.py        Configuración por variables de entorno
├── app/db.py            Conexión a PostgreSQL (SQLAlchemy 2 + psycopg 3)
├── app/errors.py        Errores RFC 9457 (application/problem+json), sin trazas
├── app/schemas.py       Modelos de entrada/salida (copian el contrato; extra = 422)
├── app/repository.py    Consultas SQL (parametrizadas)
├── app/pagination.py    Paginación de los listados por cursor (fecha + id del último elemento, en base64)
├── app/routers/         Un router por tag del contrato: auth, users, entities, platform, dpp, lifecycle, recycling
├── app/security/        PT6: passwords.py (argon2id), tokens.py (JWT + refresh),
│                        ratelimit.py (429 en el login), deps.py (rol → 403, token → 401),
│                        credentials.py (verificación de firmas: reutiliza ../tools/dpp_vc.py),
│                        wallets.py (wallet del ciudadano: solo la dirección),
│                        body_limit.py (cuerpo > 64 KB, o 256 KB en credenciales → 413)
├── app/blockchain.py    Cola de transacciones (chain_jobs) hacia el contrato de PT5; ver «Blockchain (PT5)»
├── vendor/pt5/          Gateway Python de Lucas (copia sin cambios)
├── migrations/          Alembic. 0001 aplica ../db/schema.sql tal cual (una sola fuente del esquema);
│                        0002–0004 crean los usuarios de la demo; 0005 da wallet a los ciudadanos sin ella;
│                        0006 crea la cola de la blockchain; 0007 carga 12 DPP de demo firmados;
│                        0008 los cambia por los mismos 12 con el QR en el dominio público
├── migrations/demo_dpps/ Los JWT de la 0007 (dominio ficticio id.ecochain.local; no se tocan)
├── migrations/demo_dpps_0008/ Los JWT de la 0008 (los genera ../tools/demo_dpps.py)
├── tests/               pytest (uno por regla: test_auth, test_entities_dpp, test_supply_chain, test_recycling…)
├── Dockerfile           Imagen ecochain-api (contexto: pt2-dpp-api/)
└── docker-compose.yml   Desarrollo local: PostgreSQL 16 + API
```

## Variables de entorno

| Variable | Por defecto | Para qué |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ecochain:ecochain@localhost:5432/ecochain` | Conexión a PostgreSQL. Secreta: en VM2, en `.env.production` |
| `JWT_SECRET` | — (**obligatoria**, ≥ 32 caracteres) | Secreto HS256 de los access tokens. Secreta (en VM2, en `.env.production`). Sin ella la API no arranca |
| `ACCESS_TOKEN_TTL` | `900` | Validez del access token (s) |
| `REFRESH_TOKEN_TTL` | `604800` | Validez del refresh token (s, 7 días) |
| `LOGIN_RATE_LIMIT` | `5` | Intentos de login por minuto, por IP y por email |
| `PLATFORM_PRIVATE_JWK` | — | Clave privada de la plataforma (JWK secp256k1 en JSON). Secreta (en VM2, en `.env.production`). Sin ella, `GET /v1/platform/did.json` responde `503` y un depósito que se aceptaría también; si no es válida, la API no arranca |
| `RECYCLING_SESSION_TTL` | `300` | Duración de una sesión de reciclaje (s) |
| `ML_CONFIDENCE_THRESHOLD` | `0.80` | Confianza mínima de la clasificación para aceptar un depósito |
| `ID_BASE_URL` | `https://id.ecochain.local` | Dominio del QR: un DPP nuevo tiene que llevar `{ID_BASE_URL}/dpp/{itemNumber}` como `credentialSubject.id`. **En VM2: `https://alana.shark-caiman.ts.net`**, donde `/dpp/{id}` es la página del DPP de la web app (el QR se abre con la cámara del móvil) |
| `CORS_ALLOWED_ORIGINS` | — (sin CORS) | Orígenes de la web app que pueden llamar a la API desde el navegador, separados por comas (`https://host[:puerto]`, sin barra final). `*` no se acepta; un origen mal escrito impide arrancar |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Proxies de confianza (IPs o redes CIDR, separadas por comas). La lee **uvicorn**: si la petición llega de uno de ellos, toma la IP real del cliente de `X-Forwarded-For`; si no, ignora la cabecera. Detrás del puente de la web app en Docker: `172.16.0.0/12`. `*` no se acepta (cualquiera falsificaría su IP) |
| `PORT` | `8000` | Puerto de la API (solo en la imagen) |

Generar un secreto: `head -c 32 /dev/urandom | base64`.

## Autenticación (resumen; detalle en `../docs/seguridad.md` §2)

- Contraseñas con **argon2id**. El login responde igual si el email no existe o la contraseña es mala.
- **Tamaño del cuerpo:** como máximo 64 KB (256 KB en las credenciales `application/vc+jwt`); por encima, `413` sin procesar nada (`app/security/body_limit.py`).
- **Wallet:** `POST /v1/auth/register` acepta `walletAddress` opcional; si no se envía, la API genera una (`app/security/wallets.py`) y guarda **solo la dirección** (la clave privada se descarta; los ECO quedan on-chain pero no se pueden transferir). El ciudadano puede poner la suya con `PATCH /v1/users/me`.
- **Access token** JWT HS256, 15 min, claims `iss`, `sub`, `roles`, `entityId`, `iat`, `exp`, `jti`.
  Los roles se leen de la BD al hacer login/refresh: un cambio de roles se aplica en el siguiente refresh.
- **Refresh token** opaco (256 bits), 7 días, de un solo uso (rota). En la BD solo su sha256.
  Si se reutiliza uno ya rotado, se revocan todas las sesiones del usuario.
- **Límite de intentos** en el login: 5/min por IP y por email → `429` con `Retry-After`. Está en memoria:
  vale para una réplica. Detrás de un proxy (Ingress, puente de la web app) la API ve la IP del proxy, y
  todos los usuarios compartirían el límite: por eso hay que poner el proxy en `FORWARDED_ALLOW_IPS`.
  uvicorn lee `X-Forwarded-For` de derecha a izquierda y se salta los proxies de confianza, así que las
  IPs que un cliente añada por su cuenta no cuentan (`tests/test_proxy_headers.py`). Ojo: el
  `docker-compose.yml` publica el puerto 8000; si se confía en toda la red de Docker, quien llame
  directamente a ese puerto llega desde la puerta de enlace de Docker y podría falsificar la cabecera.
  En local no importa; en producción, el puerto de la API no se publica. El límite por email no depende de esto.
  En VM2 (Podman sin root) la API ve todas las peticiones desde `10.89.0.17`, incluso por túnel SSH: ver «Despliegue».
- Autorización: `require_roles(...)` en `app/security/deps.py` (alguno de los roles del token, si no `403`).
  La propiedad del recurso la comprueba cada endpoint (ajeno → `404`).
- Entradas con campos fuera del contrato → `422` (no se puede colar `accountType` ni `roles`).

## DPP (resumen; detalle en `../docs/seguridad.md` §1 y `../api/openapi.yaml`)

`POST /v1/dpp` recibe el JWT **ya firmado** (`Content-Type: application/vc+jwt`); la clave privada no pasa nunca por la API.

```bash
# El fabricante firma con su clave y sube el resultado
python3 pt2-dpp-api/tools/dpp_vc.py issue --key <clave>.private.jwk --vc dpp.vc.json --out dpp.vc.jwt
curl -X POST http://localhost:8000/v1/dpp -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/vc+jwt" --data-binary @dpp.vc.jwt
```

- Credencial inválida → `400`, con `checks` (qué comprobación ha fallado) y `errors`. El fabricante inactivo también da `400`.
- El rol y el estado de la entidad se comprueban en la BD: el rol del token puede tener hasta 15 min de antigüedad.
- `GET /v1/dpp/{id}` responde JSON por defecto, y el JWT original, byte a byte, con `Accept: application/vc+jwt`.
- `GET /v1/dpp`: un fabricante puro solo ve sus DPP; una entidad con otro rol además, todos (`seguridad.md` §2.3).
- Blockchain: `anchorTxHash` se rellena cuando se confirma el anclaje, y `/verify` da `onChainAnchorMatches` (`null` sin blockchain configurada o si la red no responde). Ver «Blockchain (PT5)».

## Ciclo de vida: eventos DTE (resumen; detalle en `../README.md` §5 y `../api/openapi.yaml`)

El estado del envase (enviado, recibido, vendido, rellenado) cambia con **eventos firmados**: la entidad que
actúa firma un DTE (un `ObjectEvent` de EPCIS 2.0 dentro de una credencial) y lo sube **ya firmado** a
`POST /v1/dpp/{id}/events` (`Content-Type: application/vc+jwt`), igual que un DPP.

```bash
python3 pt2-dpp-api/tools/dpp_vc.py issue --key <clave>.private.jwk --vc evento.vc.json --out evento.vc.jwt
curl -X POST http://localhost:8000/v1/dpp/$DPP_ID/events -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/vc+jwt" --data-binary @evento.vc.jwt
curl http://localhost:8000/v1/dpp/$DPP_ID/events        # historial, público
```

- El tipo de evento sale de `bizStep` + `disposition` (tabla del README §5); otra combinación → `400`.
- Credencial inválida o firmada por otra entidad → `400` con `checks`. Un evento por credencial, y su
  `epcList` solo puede contener este envase.
- Roles leídos de la BD: si ninguno permite el evento → `403`. Un fabricante puro solo actúa sobre sus DPP
  (ajeno → `404`); una entidad que también es LOGISTICS puede enviar los de cualquiera.
- Transición inválida (p. ej. vender algo que está en camino, o cualquier evento tras `RECYCLED`) → `409`.
- `eventTime` en el futuro o anterior al último evento del DPP → `400`. El mismo DTE o el mismo `eventID` dos veces → `409`.
- El reciclaje (`collecting` / `recycled`) no se puede subir aquí (`403`): lo genera la plataforma en `POST /v1/recycling/deposits`.
- Se bloquea la fila del DPP mientras se evalúa: dos eventos simultáneos no pueden partir del mismo estado.

## Reciclaje (resumen; detalle en `../docs/interfaces.md` §1 y `../api/openapi.yaml`)

1. El ciudadano abre una sesión en el punto limpio (`POST /v1/recycling/sessions {pointId}`): 5 min y solo una abierta.
2. El punto limpio envía el QR y la clasificación (`POST /v1/recycling/deposits`, con `Idempotency-Key`).
3. La API cruza los datos con el DPP. Si algo falla responde `201` con `result: REJECTED` y todos los `reasons`.
   Si todo cuadra, en una transacción: depósito `ACCEPTED`, DPP en `RECYCLED` y DTE firmado por la plataforma.

- **Doble reciclaje:** se bloquea la fila del DPP mientras se evalúa; de dos depósitos simultáneos, el segundo ve `ALREADY_RECYCLED`. El índice `one_accepted_deposit_per_dpp` es la última defensa.
- **Reintentos:** la misma `Idempotency-Key` con los mismos datos devuelve el mismo depósito; con otros datos, `422`.
- **Sesión:** el punto no envía ningún id; la API usa la sesión abierta en ese punto. Si no hay exactamente una → `409` (`NO_OPEN_SESSION` o `MULTIPLE_OPEN_SESSIONS`) y no se registra nada. Solo un ciudadano a la vez por punto (limitación del prototipo, `../docs/seguridad.md` §5).
- **Recompensa:** según el material del DPP (`REWARD_BY_MATERIAL` en `app/config.py`: pila 20, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3 ECO), para la wallet del ciudadano. Los ciudadanos sin wallet propia reciben una generada al registrarse (`app/security/wallets.py`, solo la dirección); la migración `0005` se la da a los que ya existían.
- **Blockchain:** la recompensa sale en `PENDING` y pasa a `CONFIRMED` (con `txHash`) cuando `recordRecycling` de PT5 se confirma. Ver «Blockchain (PT5)».

## Blockchain (PT5)

La API usa el gateway de Lucas (`vendor/pt5/`, copia sin cambios) desde `app/blockchain.py`, con una cola
(`chain_jobs`): responde enseguida y un hilo de fondo envía las transacciones en orden (`../docs/interfaces.md` §2.4).
Sin variables `ECOCHAIN_*` no se envía nada y todo queda en `PENDING` (así van los tests y el CI). Si están a medias o mal (p. ej. `ECOCHAIN_CONTRACT_ADDRESS` sin `ECOCHAIN_ADMIN_KEY`), la API hace lo mismo: no da 500, lo avisa **una vez** en el log (`configuración de la blockchain incompleta o no válida (falta …)`) y hay que corregir las variables y reiniciar.

| Variable | Qué es |
|---|---|
| `ECOCHAIN_ENV_FILE` | Ruta al `api.env` que genera `pt5-blockchain/ecochain.sh up` (alternativa a las de abajo) |
| `ECOCHAIN_RPC_URL`, `ECOCHAIN_CHAIN_ID`, `ECOCHAIN_CONTRACT_ADDRESS` | Nodo (admite varias URL separadas por comas), red (202611) y contrato |
| `ECOCHAIN_ADMIN_KEY`, `ECOCHAIN_PLATFORM_KEY`, `ECOCHAIN_RELAYER_KEYS` | **Secretos**: claves del admin, de la plataforma y de las cuentas de empresa |
| `CHAIN_RETRY_INTERVAL` | Segundos entre reintentos si la red está caída (30) |

Probar en local (desde la raíz del repo; necesita Docker):

```bash
pt5-blockchain/ecochain.sh up            # red Besu + contrato + network/data/api.env
# a) API en Docker, unida a la red de los nodos:
docker compose -f pt2-dpp-api/backend/docker-compose.yml -f pt5-blockchain/network/api.compose.yml up --build
# b) o la API directa (uvicorn): ECOCHAIN_ENV_FILE=$PWD/pt5-blockchain/network/data/api.env
pt5-blockchain/ecochain.sh down          # parar (reset borra la cadena)
```

**En VM2** la API usa la red Besu de PT5 en VM3 (`172.16.4.60:8545`, solo red interna) desde el 20/11: anclas,
`verify` y recompensas `CONFIRMED`. Las `ECOCHAIN_*` están en `.env.production`. No se debe reiniciar la BD de VM2:
la cadena de VM3 no se reinicia y los envases ya reciclados on-chain no volverían a dar ECO.

⚠️ Si se borra la BD (`down -v`), hay que resetear también la cadena (`ecochain.sh reset` y `up`), o los envases de ejemplo ya estarán anclados y reciclados.

## Ejecutar

```bash
# Desde la raíz del repo
docker build -t ecochain-api:latest -f pt2-dpp-api/backend/Dockerfile pt2-dpp-api
docker run -p 8000:8000 -e DATABASE_URL=postgresql+psycopg://usuario:clave@host:5432/ecochain \
    -e JWT_SECRET="$(head -c 32 /dev/urandom | base64)" ecochain-api:latest
curl http://localhost:8000/health        # {"status":"ok"}

# O todo junto (PostgreSQL incluido), si está instalado el plugin docker compose
docker compose -f pt2-dpp-api/backend/docker-compose.yml up --build
```

Al arrancar, el contenedor ejecuta `alembic upgrade head` (crea o actualiza el esquema) y después la API.
Para deshacer: `alembic downgrade base`.

Los datos de PostgreSQL viven en el volumen `pgdata`: **se conservan** al reiniciar la API y con
`docker compose down`. Solo se borran con `docker compose down -v` (empezar de cero a propósito).

### Usuarios de prueba

El contrato no permite crear el primer ADMIN ni usuarios de entidad (`POST /auth/register` solo
crea ciudadanos), así que los crean las migraciones `0002` (`migrations/versions/0002_usuarios_demo.py`), `0003` (la tienda, `0003_tienda_demo.py`) y `0004` (el punto limpio, `0004_punto_reciclaje_demo.py`):
**aparecen solos en cualquier BD** donde arranque la API (cada uno en local, VM2), sin hacer nada.
Si ya existen, no se tocan. **Credenciales solo de prueba**, no las uséis en nada real:

| Usuario (`displayName`) | Email | Contraseña | Cuenta | Roles |
|---|---|---|---|---|
| La_Coordi | `coordi@ecochain.local` | `LaCoordi-Demo-2026` | `ADMIN` | `ADMIN` |
| Hacendado | `fabricante@ecochain.local` | `Fabricante-Demo-2026` | `ENTITY` | `MANUFACTURER`, `LOGISTICS` |
| CalvoCalvet | `calvocalvet@ecochain.local` | `CalvoCalvet-Demo-2026` | `CITIZEN` | `CITIZEN` |
| CalJordi | `caljordi@ecochain.local` | `CalJordi-Demo-2026` | `ENTITY` | `RETAILER` |
| PuntVerd | `puntverd@ecochain.local` | `PuntVerd-Demo-2026` | `ENTITY` | `RECYCLING_POINT` |

- El fabricante pertenece a la entidad **Hacendado** (`0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5`),
  con la clave pública de `examples/demo-keys/`: puede subir tal cual los DPP de `examples/`
  (`POST /v1/dpp` con `Content-Type: application/vc+jwt` y `examples/dpp-example.vc.jwt` → `201`), y
  después el envío de ejemplo (`POST /v1/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12/events` con
  `examples/dte-shipped-example.vc.jwt` → `201`, el DPP pasa a `IN_TRANSIT`). Como también es LOGISTICS,
  puede registrar la recepción (`RECEIVED`).
- La tienda es la entidad **Supermercats Cal Jordi** (`31c3ba83-5a6c-4083-9a37-d9a60bd266ed`, rol
  `RETAILER`), con su clave en `examples/demo-keys/`: firma y sube la recepción (`RECEIVED`) y la venta
  (`SOLD`). Cadena completa: Hacendado crea y envía → Cal Jordi recibe y vende → el punto limpio recicla.
  Ya firmados en `examples/`: `dte-received-example.vc.jwt` y `dte-sold-example.vc.jwt` (con el token de CalJordi,
  y después del envío).
- El punto limpio es la entidad **Punt Verd Demo** (`1b6f675f-765b-4971-b8d4-bc8fe279d84d`, rol
  `RECYCLING_POINT`): el ciudadano abre la sesión con `POST /v1/recycling/sessions {"pointId": "1b6f675f-…"}` y el
  la web app del punto limpio (sesión de PuntVerd, con el modelo de PT1 en el navegador) registra el depósito con `POST /v1/recycling/deposits`. Los DTE de reciclaje los
  firma la plataforma, así que su clave de `examples/demo-keys/` no se usa en la demo.
- **DPP de demo ya cargados** (migraciones `0007` y `0008`): 12 envases de Hacendado, 2 por clase del modelo de PT1
  (lata → `metal`, botella PET → `plastic`, botella de vidrio → `glass`, brick → `cardboard`, pila → `battery`,
  camiseta → `clothes`). Sus QR para imprimir están en `examples/demo-dpps/` (`hoja-qr.png`, los 12 juntos);
  cada QR contiene el `productId` (`https://alana.shark-caiman.ts.net/dpp/3f0a6c1e-…`), que con la cámara
  del móvil abre la página del DPP en VM2. La `0008` (18/11) sustituyó a los de la `0007`, que llevaban el
  dominio ficticio `id.ecochain.local`: los QR impresos antes ya no valen. Un envase aceptado queda
  `RECYCLED` y ya no se puede volver a reciclar: en local, `docker compose down -v` deja la BD como nueva.
- CalvoCalvet recibe una wallet generada con la migración `0005` (cada BD, una dirección distinta).
- Más ciudadanos: `POST /v1/auth/register` (contraseña de 10 caracteres o más); sin `walletAddress`, se les genera una.

## Tests

```bash
pip install -r pt2-dpp-api/backend/requirements.txt pytest httpx
# PostgreSQL de pruebas (la BD de TEST_DATABASE_URL se BORRA entera al empezar)
docker run -d --rm --name ecochain-test-db -e POSTGRES_USER=ecochain -e POSTGRES_PASSWORD=ecochain \
    -e POSTGRES_DB=ecochain_test -p 55432:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg://ecochain:ecochain@localhost:55432/ecochain_test pytest pt2-dpp-api/backend/tests
```

Sin `TEST_DATABASE_URL`, los tests que necesitan BD se saltan (no fallan). El nombre de la BD tiene que
acabar en `_test` (p. ej. `ecochain_test`): si no, los tests se paran sin tocarla, para no vaciar por
despiste la de desarrollo (`ecochain`) ni la de VM2.

Los tests de `backend/` y de `resolver/` se ejecutan **por separado**: los dos tienen un módulo `app`
y pytest no puede cargarlos en la misma sesión.

## Despliegue (PT3)

- En VM2, con **Podman**: `docker-compose.yml` y `scripts/deploy.sh` de la raíz del repo (los mantiene
  Alèxia). El CI construye `ghcr.io/alexia-cpu/ecochaindpp-api:<sha>` y la despliega por SSH.
- Variables en `.env.production` (no se suben al repo): `DATABASE_URL`, `JWT_SECRET`,
  `PLATFORM_PRIVATE_JWK`, `CORS_ALLOWED_ORIGINS` y `FORWARDED_ALLOW_IPS` (tabla de arriba). La imagen no
  lleva ningún secreto.
- La API solo escucha en `127.0.0.1:8000` de VM2. Desde fuera se llega por el túnel HTTPS
  (`https://alana.shark-caiman.ts.net/v1/…`, ver «HTTPS para la demo») o, con la VPN de la UPC, por túnel
  SSH (`ssh -p 22041 -L 18000:127.0.0.1:8000 alumne@nattech.fib.upc.edu`).
- `FORWARDED_ALLOW_IPS=10.89.0.0/24` (red de Podman): la API solo se fía de `X-Forwarded-For` si viene del
  puente. Aun así, con Podman sin root todos los clientes llegan con la misma IP interna, así que el límite
  de login **por IP** se comparte (el de por email funciona). Riesgo aceptado del prototipo.
- Al arrancar, `alembic upgrade head` crea o actualiza el esquema, los usuarios de la demo (`0002`–`0004`), las wallets (`0005`), la cola de la blockchain (`0006`) y los DPP de demo (`0007`, sustituidos por la `0008`).
- Healthcheck sobre `GET /health`, puerto 8000.
- La imagen corre como usuario sin privilegios (`appuser`, uid 10001).
- **Prueba de humo:** `python3 tools/smoke_vm2.py [URL]` (desde `pt2-dpp-api/`; solo librería estándar).
  Por defecto usa `http://127.0.0.1:18000` (el túnel SSH de arriba). Comprueba `/health`, la clave de la
  plataforma, los logins de CalvoCalvet y PuntVerd, que estén los 12 DPP de demo y en qué estado, la
  verificación de una lata y una sesión con un depósito **rechazado a propósito** (confianza 0.10 →
  `LOW_CONFIDENCE`), para no gastar ningún envase de la demo. `--solo-lectura` se salta la sesión y el depósito.
  Hace 2 logins: no lo lances más de dos veces por minuto (límite por IP). Por el túnel:
  `python3 tools/smoke_vm2.py https://alana.shark-caiman.ts.net` (ahí `/health` no se expone; usa `/v1/healthz`).
- **Monitor de la demo:** `tools/demo_monitor.sh` (en VM2; tmux con la actividad en lenguaje normal, la
  blockchain y la API). Solo lee: no toca la BD ni los contenedores.

### HTTPS para la demo (túnel)

La FIB no puede dar IP pública ni dominio (respuesta del 16/11). Sin HTTPS, el navegador del móvil del
punto limpio no deja usar la cámara, así que no se podría leer el QR ni clasificar. Solución, en uso
desde el 17/11: un **túnel saliente** desde VM2 con **Tailscale Funnel** → `https://alana.shark-caiman.ts.net`
(certificado válido, nombre fijo, sin abrir puertos). Camino: Funnel → nginx de la web app → puente Go → API.
Usado en la demo del 27/11 y en la presentación final.

Lo que necesita la API:

- **El túnel apunta a la web app, no a la API.** La web app (nginx de `webapp/frontend`) sirve las
  páginas y reenvía `/v1/` al puente Go, que a su vez lo pasa a la API. El navegador lo ve todo en el mismo
  origen, así que **no hace falta CORS**: `CORS_ALLOWED_ORIGINS` puede quedarse vacía. Solo habría que poner
  `https://<máquina>.<tailnet>.ts.net` si algún día el navegador llamara a la API directamente.
- **`FORWARDED_ALLOW_IPS`:** la red desde la que el puente llega a la API (con Podman, la red del compose,
  p. ej. `10.89.0.0/24`; con Docker, `172.16.0.0/12`, como en `webapp/pt2-api.override.yml`). El nginx de la
  web app añade la IP del cliente a `X-Forwarded-For` y el puente la conserva. Hay que comprobarlo en
  `podman logs` con un login desde fuera: tiene que salir la IP del móvil, no la de una red interna. Si no
  sale, todos comparten el límite de 5 logins/min.
- En VM2 corren `db`, `api`, `bridge` y `web` en un mismo compose (desde el 16/11), contra la misma BD.
- Los DID siguen siendo `did:web:api.ecochain.local:…`. El túnel no los cambia, y la verificación de la
  demo no los resuelve por red.
