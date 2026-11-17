"""EcoChain DPP API (PT2 + PT6).

Implementa el contrato de api/openapi.yaml. De momento:

  GET  /health                 → 200 {"status": "ok"} (para Kubernetes; no consulta la BD)
  POST /v1/auth/register       registro de ciudadano
  POST /v1/auth/login          access + refresh token (límite de intentos → 429)
  POST /v1/auth/refresh        rotación del refresh token
  GET  /v1/users/me            perfil
  PATCH /v1/users/me           displayName, walletAddress
  POST /v1/entities            alta de entidad (ADMIN)
  GET  /v1/entities/{id}       datos públicos; /did.json, su DID document
  GET  /v1/platform/did.json   DID document de la plataforma
  POST/GET /v1/dpp             registrar un DPP firmado / listar
  GET  /v1/dpp/{id}            consultar (JSON o el vc+jwt original)
  POST/GET /v1/dpp/{id}/versions, GET .../{version}, POST /v1/dpp/{id}/verify
  POST /v1/recycling/sessions, DELETE .../{id}   sesión del ciudadano en un punto limpio
  POST /v1/recycling/deposits, GET .../{id}      depósito con validación cruzada DPP + ML
  GET  /v1/users/me/deposits                     historial del ciudadano
  GET  /v1/dpp/{id}/events                       historial del ciclo de vida (DTE firmados)

  POST /v1/dpp/{id}/events                       eventos de la cadena de suministro

Blockchain (PT5): app/blockchain.py. Las escrituras on-chain van por una cola (chain_jobs) y un
hilo de fondo; sin configuración de la blockchain, quedan en PENDING.

CORS: solo para los orígenes de CORS_ALLOWED_ORIGINS (la web app de PT4); ver config.py.
Cuerpos de más de 64 KB (credenciales: 256 KB) → 413; ver app/security/body_limit.py.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import blockchain, config, errors
from .routers import auth, dpp, entities, lifecycle, platform, recycling, users
from .security.body_limit import BodySizeLimit
from .security.credentials import check_platform_key


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.check()  # sin JWT_SECRET no arranca
    check_platform_key()
    blockchain.start_worker()  # solo si hay blockchain configurada (ECOCHAIN_*)
    yield


app = FastAPI(
    title="EcoChain DPP API",
    version="0.4.0",
    description="Digital Product Passport y reciclaje (UNTP v0.8.0). Contrato: api/openapi.yaml.",
    lifespan=lifespan,
)
errors.install(app)
# Tamaño máximo del cuerpo (413). Se añade antes que CORS para que CORS quede por fuera y el
# navegador de la web app también pueda leer el 413.
app.add_middleware(BodySizeLimit)

if config.CORS_ALLOWED_ORIGINS:
    # Autenticación con "Authorization: Bearer", no con cookies: allow_credentials=False.
    # Se exponen las cabeceras que la web app necesita leer (Location tras crear, Retry-After en 429).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Idempotency-Key"],
        expose_headers=["Location", "Retry-After"],
        allow_credentials=False,
        max_age=600,
    )

app.include_router(auth.router, prefix="/v1")
app.include_router(users.router, prefix="/v1")
app.include_router(entities.router, prefix="/v1")
app.include_router(platform.router, prefix="/v1")
app.include_router(dpp.router, prefix="/v1")
app.include_router(lifecycle.router, prefix="/v1")
app.include_router(recycling.router, prefix="/v1")


@app.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}
