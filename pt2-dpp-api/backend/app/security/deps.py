"""Dependencias de FastAPI para autenticar y autorizar (docs/seguridad.md §2.2).

    @router.get("/algo")
    def algo(user: CurrentUser = Depends(require_roles("MANUFACTURER", "ADMIN"))): ...

1. Rol: basta con que el token tenga ALGUNO de los roles permitidos (una entidad con varios
   roles suma los permisos de todos). Si no → 403.
2. Propiedad: la comprueba cada endpoint con `user.user_id` / `user.entity_id`. Si el recurso
   es de otro → 404 (no 403), para no revelar que existe (evita IDOR).

Los roles salen del token, que dura 15 min: si el ADMIN cambia los roles de una entidad,
el cambio se aplica en el siguiente login o refresh.
"""
from __future__ import annotations

from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..errors import ApiError, unauthorized
from .tokens import decode_access_token

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    roles: frozenset[str]
    entity_id: str | None


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise unauthorized()
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    roles = claims["roles"]
    if not isinstance(roles, list) or not roles:
        raise unauthorized()
    return CurrentUser(claims["sub"], frozenset(roles), claims.get("entityId"))


def require_roles(*allowed: str):
    allowed_set = frozenset(allowed)

    def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not (user.roles & allowed_set):
            raise ApiError(403, "Forbidden", "Tu rol no permite esta operación")
        return user

    return dependency
