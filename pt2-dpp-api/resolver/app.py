"""
EcoChain Identity Resolver (PT2).

Servicio al que apunta el QR de cada envase: https://id.ecochain.local/dpp/{itemId}
Implementa el contrato de api/resolver.openapi.yaml (UNTP Identity Resolver):

  GET /dpp/{itemId}                     → 302 al DPP (enlace por defecto): la página de la web app si
                                          lo pide un navegador, el JSON de la API si lo pide un programa
  GET /dpp/{itemId}?linkType=linkset    → 200 con el linkset (RFC 9264)
  GET /dpp/{itemId}?linkType=all        → igual que linkset
  GET /dpp/{itemId}?linkType=dpp|dte    → 302 a ese enlace
  GET /health                           → 200 (para Kubernetes)

El resolver NO verifica nada: solo indica dónde están las credenciales.
De momento construye los enlaces a partir del identificador; cuando exista la API,
podrá comprobar que el envase existe antes de responder (CHECK_EXISTS).

Negociación de contenido (como un resolver GS1 Digital Link / ISO 18975, en el que se basa UNTP): el
enlace dpp tiene dos representaciones, la página legible de la web app (text/html) y el JSON de la
API (application/json). Quien escanea el QR con la cámara del móvil abre un navegador, que pide
text/html, y llega a la página; un programa recibe el JSON. Nadie tiene que interpretar la URL del QR.

Configuración por variables de entorno:
  API_BASE_URL   URL base de la API         (por defecto https://api.ecochain.local/v1)
  ID_BASE_URL    URL base de los QR         (por defecto https://id.ecochain.local)
  WEBAPP_URL     URL base de la web app (PT4), que muestra el DPP en {WEBAPP_URL}/dpp/{itemId}.
                 Vacía (por defecto): no hay página y todo va al JSON de la API
"""
from __future__ import annotations

import os
import uuid

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse, RedirectResponse

API_BASE_URL = os.getenv("API_BASE_URL", "https://api.ecochain.local/v1").rstrip("/")
ID_BASE_URL = os.getenv("ID_BASE_URL", "https://id.ecochain.local").rstrip("/")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")

LINK_TYPES = {
    "dpp": "https://test.uncefact.org/vocabulary/link-type/dpp",
    "dte": "https://test.uncefact.org/vocabulary/link-type/dte",
}

app = FastAPI(
    title="EcoChain Identity Resolver",
    version="0.4.0",
    description="Resolución del identificador del QR a sus credenciales (UNTP Identity Resolver).",
)


def build_links(item_id: str) -> dict[str, list[dict]]:
    """Enlaces de un envase, por tipo corto (dpp, dte). El primero de cada lista es el que se usa
    si el cliente no prefiere otro formato; el JSON de la API es siempre el enlace por defecto."""
    dpp = f"{API_BASE_URL}/dpp/{item_id}"
    links = {
        "dpp": [{"href": dpp, "type": "application/json",
                 "title": "Digital Product Passport (versión vigente)", "hreflang": ["es"], "default": True}],
        "dte": [{"href": f"{dpp}/events", "type": "application/json",
                 "title": "Eventos de trazabilidad (EPCIS)"}],
    }
    if WEBAPP_URL:
        links["dpp"].append({"href": f"{WEBAPP_URL}/dpp/{item_id}", "type": "text/html",
                             "title": "Digital Product Passport (página)", "hreflang": ["en"]})
    return links


def build_linkset(item_id: str) -> dict:
    context = {"anchor": f"{ID_BASE_URL}/dpp/{item_id}"}
    for short, targets in build_links(item_id).items():
        context[LINK_TYPES[short]] = targets
    return {"linkset": [context]}


def _quality(accept: str, media_type: str) -> float:
    """Cuánto acepta el cliente ese tipo según la cabecera Accept (RFC 9110 §12.5.1): el rango más
    específico que lo cubre manda (text/html > text/* > */*). 0 si no lo acepta."""
    best, best_q = -1, 0.0
    main = media_type.split("/")[0]
    for part in accept.split(","):
        fields = [f.strip() for f in part.split(";")]
        rng = fields[0].lower()
        specificity = {media_type: 2, f"{main}/*": 1, "*/*": 0}.get(rng)
        if specificity is None or specificity < best:
            continue
        q = 1.0
        for param in fields[1:]:
            name, _, value = param.partition("=")
            if name.strip().lower() == "q":
                try:
                    q = float(value)
                except ValueError:
                    q = 0.0
        best, best_q = specificity, q
    return best_q


def choose(targets: list[dict], accept: str | None) -> dict:
    """El enlace cuyo formato prefiere el cliente. En empate (p. ej. */*, como curl), el primero:
    así un programa sigue recibiendo el JSON. Un navegador pide text/html con más prioridad."""
    if not accept:
        return targets[0]
    return max(targets, key=lambda t: _quality(accept, t["type"]))  # max devuelve el primero en empate


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/dpp/{item_id}")
def resolve(item_id: str, linkType: str | None = Query(default=None),
            accept: str | None = Header(default=None)):
    try:
        item_id = str(uuid.UUID(item_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Identificador desconocido")

    linkset_url = f"{ID_BASE_URL}/dpp/{item_id}?linkType=linkset"
    # Vary: la misma URL redirige a sitios distintos según Accept (que ninguna caché lo mezcle)
    link_header = {"Link": f'<{linkset_url}>; rel="linkset"', "Vary": "Accept"}

    if linkType in ("linkset", "all"):
        return JSONResponse(build_linkset(item_id), media_type="application/linkset+json")

    links = build_links(item_id)
    if linkType is None:
        short = "dpp"                                       # enlace por defecto
    else:
        short = next((k for k, v in LINK_TYPES.items() if linkType in (k, v)), None)
        if short is None:
            raise HTTPException(status_code=404, detail=f"Tipo de enlace no disponible: {linkType}")
    target = choose(links[short], accept)["href"]

    return RedirectResponse(target, status_code=302, headers=link_header)
