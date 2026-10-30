"""
EcoChain Identity Resolver (PT2).

Servicio al que apunta el QR de cada envase: https://id.ecochain.local/dpp/{itemId}
Implementa el contrato de api/resolver.openapi.yaml (UNTP Identity Resolver):

  GET /dpp/{itemId}                     → 302 al DPP (enlace por defecto)
  GET /dpp/{itemId}?linkType=linkset    → 200 con el linkset (RFC 9264)
  GET /dpp/{itemId}?linkType=all        → igual que linkset
  GET /dpp/{itemId}?linkType=dpp|dte    → 302 a ese enlace
  GET /health                           → 200 (para Kubernetes)

El resolver NO verifica nada: solo indica dónde están las credenciales.
De momento construye los enlaces a partir del identificador; cuando exista la API,
podrá comprobar que el envase existe antes de responder (CHECK_EXISTS).

Configuración por variables de entorno:
  API_BASE_URL   URL base de la API         (por defecto https://api.ecochain.local/v1)
  ID_BASE_URL    URL base de los QR         (por defecto https://id.ecochain.local)
"""
from __future__ import annotations

import os
import uuid

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, RedirectResponse

API_BASE_URL = os.getenv("API_BASE_URL", "https://api.ecochain.local/v1").rstrip("/")
ID_BASE_URL = os.getenv("ID_BASE_URL", "https://id.ecochain.local").rstrip("/")

LINK_TYPES = {
    "dpp": "https://test.uncefact.org/vocabulary/link-type/dpp",
    "dte": "https://test.uncefact.org/vocabulary/link-type/dte",
}

app = FastAPI(
    title="EcoChain Identity Resolver",
    version="0.3.0",
    description="Resolución del identificador del QR a sus credenciales (UNTP Identity Resolver).",
)


def build_links(item_id: str) -> dict[str, dict]:
    """Enlaces de un envase, por tipo corto (dpp, dte)."""
    dpp = f"{API_BASE_URL}/dpp/{item_id}"
    return {
        "dpp": {"href": dpp, "type": "application/json",
                "title": "Digital Product Passport (versión vigente)", "hreflang": ["es"], "default": True},
        "dte": {"href": f"{dpp}/events", "type": "application/json",
                "title": "Eventos de trazabilidad (EPCIS)"},
    }


def build_linkset(item_id: str) -> dict:
    links = build_links(item_id)
    context = {"anchor": f"{ID_BASE_URL}/dpp/{item_id}"}
    for short, target in links.items():
        context[LINK_TYPES[short]] = [target]
    return {"linkset": [context]}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/dpp/{item_id}")
def resolve(item_id: str, linkType: str | None = Query(default=None)):
    try:
        item_id = str(uuid.UUID(item_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Identificador desconocido")

    linkset_url = f"{ID_BASE_URL}/dpp/{item_id}?linkType=linkset"
    link_header = {"Link": f'<{linkset_url}>; rel="linkset"'}

    if linkType in ("linkset", "all"):
        return JSONResponse(build_linkset(item_id), media_type="application/linkset+json")

    links = build_links(item_id)
    if linkType is None:
        target = links["dpp"]["href"]                       # enlace por defecto
    else:
        short = next((k for k, v in LINK_TYPES.items() if linkType in (k, v)), None)
        if short is None:
            raise HTTPException(status_code=404, detail=f"Tipo de enlace no disponible: {linkType}")
        target = links[short]["href"]

    return RedirectResponse(target, status_code=302, headers=link_header)
