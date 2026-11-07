"""Hash de contraseñas con argon2id (parámetros por defecto de argon2-cffi, recomendados por RFC 9106)."""
from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()  # argon2id

# Hash de una contraseña cualquiera. Se verifica contra él cuando el email no existe, para que
# el login tarde lo mismo exista o no el usuario (no se puede averiguar qué emails hay registrados).
_DUMMY_HASH = _hasher.hash("contraseña-que-no-es-de-nadie")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False
