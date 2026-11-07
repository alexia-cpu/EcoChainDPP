"""Tokens de sesión.

- Access token: JWT HS256 de 15 min con los claims de docs/seguridad.md §2.1
  (sub, roles, entityId, iat, exp, jti) + iss. Se verifica sin ir a la BD.
- Refresh token: cadena aleatoria opaca de 256 bits. En la BD solo se guarda su sha256,
  así que si alguien lee la tabla no puede usar los tokens.
"""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid

import jwt

from .. import config


def create_access_token(user_id: str, roles: list[str], entity_id: str | None) -> str:
    now = int(time.time())
    claims = {
        "iss": config.JWT_ISSUER,
        "sub": user_id,
        "roles": roles,
        "entityId": entity_id,
        "iat": now,
        "exp": now + config.ACCESS_TOKEN_TTL,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Devuelve los claims o lanza jwt.InvalidTokenError (firma, caducidad, emisor, claims)."""
    return jwt.decode(
        token,
        config.JWT_SECRET,
        algorithms=[config.JWT_ALGORITHM],  # lista fija: evita el ataque alg=none / cambio de algoritmo
        issuer=config.JWT_ISSUER,
        options={"require": ["sub", "roles", "iat", "exp", "jti", "iss"]},
    )


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
