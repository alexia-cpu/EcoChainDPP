"""Límite de tamaño del cuerpo de las peticiones (PT6).

Sin límite, cualquiera podría mandar un cuerpo de cientos de MB: la API lo leería entero en memoria
antes de validarlo (FastAPI lee todo el JSON y después Pydantic lo comprueba).

- JSON y cualquier otro tipo: como máximo MAX_JSON_BODY_BYTES (64 KB; las peticiones reales ocupan
  menos de 1 KB).
- Credenciales (application/vc+jwt): el router ya corta a MAX_CREDENTIAL_BYTES (256 KB) con un 400 que
  explica el motivo. Aquí solo hay un tope de seguridad un poco por encima, para no quitarle ese mensaje.

Se comprueba dos veces: la cabecera Content-Length (se rechaza sin leer nada) y los bytes que llegan de
verdad, porque una petición con Transfer-Encoding: chunked no la lleva, y un cliente puede mentir en ella.
Respuesta: 413 en formato RFC 9457.
"""
from __future__ import annotations

from fastapi import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .. import config
from ..errors import problem

VC_JWT = "application/vc+jwt"
TITLE = "Content Too Large"


def limit_for(content_type: str) -> int:
    if content_type.split(";")[0].strip().lower() == VC_JWT:
        return config.MAX_CREDENTIAL_BYTES + 1024  # el router da antes su 400 con detalle
    return config.MAX_JSON_BODY_BYTES


def _detail(limit: int) -> str:
    return f"El cuerpo de la petición supera el máximo de {limit // 1024} KB"


class BodySizeLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        limit = limit_for(headers.get("content-type", ""))

        length = headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > limit):
            if length.isdigit():
                response = problem(413, TITLE, _detail(limit))
            else:
                response = problem(400, "Bad Request", "Content-Length no válido")
            await response(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # Lo recoge el manejador de errores de la app (errors.py) → 413 RFC 9457
                    raise HTTPException(413, TITLE)
            return message

        await self.app(scope, limited_receive, send)
