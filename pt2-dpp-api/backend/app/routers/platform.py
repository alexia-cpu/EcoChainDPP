"""tag platform: GET /platform/did.json (público). Solo expone la parte pública de la clave."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..errors import ApiError
from ..security.credentials import platform_did_document

router = APIRouter(prefix="/platform", tags=["platform"])


@router.get("/did.json", operation_id="getPlatformDidDocument")
def get_platform_did_document() -> JSONResponse:
    document = platform_did_document()
    if document is None:
        raise ApiError(503, "Service Unavailable", "La clave de la plataforma no está configurada")
    return JSONResponse(document, media_type="application/did+json")
