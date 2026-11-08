"""Errores en formato RFC 9457 (application/problem+json), sin trazas ni SQL."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM_JSON = "application/problem+json"


class ApiError(Exception):
    """Error de la API. `headers` permite añadir p. ej. WWW-Authenticate o Retry-After;
    `extra`, campos adicionales del problema (RFC 9457), p. ej. las comprobaciones fallidas."""

    def __init__(self, status: int, title: str, detail: str | None = None,
                 headers: dict[str, str] | None = None, **extra):
        self.status, self.title, self.detail, self.headers = status, title, detail, headers
        self.extra = extra


def problem(status: int, title: str, detail: str | None = None,
            headers: dict[str, str] | None = None, **extra) -> JSONResponse:
    body = {"type": "about:blank", "title": title, "status": status}
    if detail:
        body["detail"] = detail
    body.update(extra)
    return JSONResponse(body, status_code=status, headers=headers, media_type=PROBLEM_JSON)


def unauthorized(detail: str = "Falta el token o no es válido") -> ApiError:
    return ApiError(401, "Unauthorized", detail, {"WWW-Authenticate": "Bearer"})


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return problem(exc.status, exc.title, exc.detail, exc.headers, **exc.extra)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        return problem(exc.status_code, str(exc.detail), headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        # Solo la ubicación y el mensaje de cada error: nunca el valor recibido
        # (podría ser una contraseña).
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return problem(422, "Datos inválidos", errors=errors)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception):
        return problem(500, "Error interno")
