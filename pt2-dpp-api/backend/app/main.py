"""EcoChain DPP API (PT2 + PT6).

Implementa el contrato de api/openapi.yaml. De momento:

  GET  /health                 → 200 {"status": "ok"} (para Kubernetes; no consulta la BD)
  POST /v1/auth/register       registro de ciudadano
  POST /v1/auth/login          access + refresh token (límite de intentos → 429)
  POST /v1/auth/refresh        rotación del refresh token
  GET  /v1/users/me            perfil
  PATCH /v1/users/me           displayName, walletAddress

El resto de routers (entities, platform, dpp, lifecycle, recycling) se irán añadiendo.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import config, errors
from .routers import auth, users


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.check()  # sin JWT_SECRET no arranca
    yield


app = FastAPI(
    title="EcoChain DPP API",
    version="0.4.0",
    description="Digital Product Passport y reciclaje (UNTP v0.8.0). Contrato: api/openapi.yaml.",
    lifespan=lifespan,
)
errors.install(app)

app.include_router(auth.router, prefix="/v1")
app.include_router(users.router, prefix="/v1")


@app.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}
