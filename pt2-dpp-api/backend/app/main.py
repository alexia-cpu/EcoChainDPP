"""EcoChain DPP API (PT2 + PT6) — esqueleto.

Implementa el contrato de api/openapi.yaml. De momento solo:

  GET /health   → 200 {"status": "ok"} (para Kubernetes; no consulta la BD)

Los endpoints del contrato van bajo /v1 y se irán añadiendo como routers
(auth, users, entities, platform, dpp, lifecycle, recycling).
"""
from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(
    title="EcoChain DPP API",
    version="0.4.0",
    description="Digital Product Passport y reciclaje (UNTP v0.8.0). Contrato: api/openapi.yaml.",
)


@app.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}
