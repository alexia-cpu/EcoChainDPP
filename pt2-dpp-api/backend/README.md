# EcoChain DPP API (PT2 + PT6)

Implementación de la API REST definida en `../api/openapi.yaml`, con FastAPI + PostgreSQL.
Estado: **esqueleto** (`GET /health` + base de datos con migraciones). Los endpoints se añaden por fases
(issues 8–14 de `../docs/issues-github.md`).

```
backend/
├── app/main.py          Aplicación FastAPI (GET /health; los endpoints irán bajo /v1)
├── app/config.py        Configuración por variables de entorno
├── app/db.py            Conexión a PostgreSQL (SQLAlchemy 2 + psycopg 3)
├── migrations/          Alembic. 0001 aplica ../db/schema.sql tal cual (una sola fuente del esquema)
├── tests/               pytest
├── Dockerfile           Imagen ecochain-api (contexto: pt2-dpp-api/)
└── docker-compose.yml   Desarrollo local: PostgreSQL 16 + API
```

## Variables de entorno

| Variable | Por defecto | Para qué |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://ecochain:ecochain@localhost:5432/ecochain` | Conexión a PostgreSQL. En Kubernetes, desde un Secret |
| `PORT` | `8000` | Puerto de la API (solo en la imagen) |

## Ejecutar

```bash
# Desde la raíz del repo
docker build -t ecochain-api:latest -f pt2-dpp-api/backend/Dockerfile pt2-dpp-api
docker run -p 8000:8000 -e DATABASE_URL=postgresql+psycopg://usuario:clave@host:5432/ecochain ecochain-api:latest
curl http://localhost:8000/health        # {"status":"ok"}

# O todo junto (PostgreSQL incluido), si está instalado el plugin docker compose
docker compose -f pt2-dpp-api/backend/docker-compose.yml up --build
```

Al arrancar, el contenedor ejecuta `alembic upgrade head` (crea o actualiza el esquema) y después la API.
Para deshacer: `alembic downgrade base`.

## Tests

```bash
pip install -r pt2-dpp-api/backend/requirements.txt pytest httpx
pytest pt2-dpp-api/backend/tests
```

Los tests de `backend/` y de `resolver/` se ejecutan **por separado**: los dos tienen un módulo `app`
y pytest no puede cargarlos en la misma sesión.

## Kubernetes (PT3)

- `livenessProbe` y `readinessProbe` sobre `GET /health`, puerto 8000.
- `DATABASE_URL` desde un Secret; la imagen no lleva ningún secreto.
- La imagen corre como usuario sin privilegios (`appuser`, uid 10001).
