# EcoChain DPP API (PT2 + PT6)

Implementación de la API REST definida en `../api/openapi.yaml`, con FastAPI + PostgreSQL.
Estado: `GET /health`, base de datos con migraciones y **autenticación** (issue 8, PT6):
`POST /v1/auth/register`, `/v1/auth/login`, `/v1/auth/refresh` y `GET/PATCH /v1/users/me`.
El resto de endpoints se añaden por fases (issues 9–14 de `../docs/issues-github.md`).

```
backend/
├── app/main.py          Aplicación FastAPI (GET /health; los endpoints van bajo /v1)
├── app/config.py        Configuración por variables de entorno
├── app/db.py            Conexión a PostgreSQL (SQLAlchemy 2 + psycopg 3)
├── app/errors.py        Errores RFC 9457 (application/problem+json), sin trazas
├── app/schemas.py       Modelos de entrada/salida (copian el contrato; extra = 422)
├── app/repository.py    Consultas SQL (parametrizadas) de usuarios y refresh tokens
├── app/routers/         Un router por tag del contrato: auth.py, users.py
├── app/security/        PT6: passwords.py (argon2id), tokens.py (JWT + refresh),
│                        ratelimit.py (429 en el login), deps.py (rol → 403, token → 401)
├── migrations/          Alembic. 0001 aplica ../db/schema.sql tal cual (una sola fuente del esquema)
├── tests/               pytest
├── Dockerfile           Imagen ecochain-api (contexto: pt2-dpp-api/)
└── docker-compose.yml   Desarrollo local: PostgreSQL 16 + API
```

## Variables de entorno

| Variable | Por defecto | Para qué |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ecochain:ecochain@localhost:5432/ecochain` | Conexión a PostgreSQL. En Kubernetes, desde un Secret |
| `JWT_SECRET` | — (**obligatoria**, ≥ 32 caracteres) | Secreto HS256 de los access tokens. En Kubernetes, desde un Secret. Sin ella la API no arranca |
| `ACCESS_TOKEN_TTL` | `900` | Validez del access token (s) |
| `REFRESH_TOKEN_TTL` | `604800` | Validez del refresh token (s, 7 días) |
| `LOGIN_RATE_LIMIT` | `5` | Intentos de login por minuto, por IP y por email |
| `PORT` | `8000` | Puerto de la API (solo en la imagen) |

Generar un secreto: `head -c 32 /dev/urandom | base64`.

## Autenticación (resumen; detalle en `../docs/seguridad.md` §2)

- Contraseñas con **argon2id**. El login responde igual si el email no existe o la contraseña es mala.
- **Access token** JWT HS256, 15 min, claims `iss`, `sub`, `roles`, `entityId`, `iat`, `exp`, `jti`.
  Los roles se leen de la BD al hacer login/refresh: un cambio de roles se aplica en el siguiente refresh.
- **Refresh token** opaco (256 bits), 7 días, de un solo uso (rota). En la BD solo su sha256.
  Si se reutiliza uno ya rotado, se revocan todas las sesiones del usuario.
- **Límite de intentos** en el login: 5/min por IP y por email → `429` con `Retry-After`. Está en memoria:
  vale para una réplica. Detrás del Ingress la IP que ve la API es la del proxy, así que el límite por IP
  necesita que PT3 confirme la cabecera `X-Forwarded-For` de confianza (pendiente); el límite por email funciona igual.
- Autorización: `require_roles(...)` en `app/security/deps.py` (alguno de los roles del token, si no `403`).
  La propiedad del recurso la comprueba cada endpoint (ajeno → `404`).
- Entradas con campos fuera del contrato → `422` (no se puede colar `accountType` ni `roles`).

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

## Tests

```bash
pip install -r pt2-dpp-api/backend/requirements.txt pytest httpx
# PostgreSQL de pruebas (la BD de TEST_DATABASE_URL se BORRA entera al empezar)
docker run -d --rm --name ecochain-test-db -e POSTGRES_USER=ecochain -e POSTGRES_PASSWORD=ecochain \
    -e POSTGRES_DB=ecochain_test -p 55432:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg://ecochain:ecochain@localhost:55432/ecochain_test pytest pt2-dpp-api/backend/tests
```

Sin `TEST_DATABASE_URL`, los tests que necesitan BD se saltan (no fallan).

Los tests de `backend/` y de `resolver/` se ejecutan **por separado**: los dos tienen un módulo `app`
y pytest no puede cargarlos en la misma sesión.

## Kubernetes (PT3)

- `livenessProbe` y `readinessProbe` sobre `GET /health`, puerto 8000.
- `DATABASE_URL` y `JWT_SECRET` desde un Secret; la imagen no lleva ningún secreto.
- La imagen corre como usuario sin privilegios (`appuser`, uid 10001).
