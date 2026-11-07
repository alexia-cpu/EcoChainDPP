"""Consultas SQL de usuarios y refresh tokens.

Se usa SQL directo (SQLAlchemy Core + text) porque el esquema vive en db/schema.sql: así no
hay una segunda definición de las tablas que mantener. Los valores siempre van como
parámetros (:nombre), nunca concatenados: sin inyección SQL.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import config
from .schemas import User

_USER_COLUMNS = """
    u.user_id::text AS user_id, u.email, u.display_name, u.account_type::text AS account_type,
    u.entity_id::text AS entity_id, u.wallet_address, r.roles
"""


def _to_user(row) -> User:
    return User(
        userId=row.user_id, email=row.email, displayName=row.display_name,
        accountType=row.account_type, roles=list(row.roles), entityId=row.entity_id,
        walletAddress=row.wallet_address,
    )


def get_user(session: Session, user_id: str) -> User | None:
    row = session.execute(text(f"""
        SELECT {_USER_COLUMNS}
        FROM users u JOIN user_roles r USING (user_id)
        WHERE u.user_id = CAST(:id AS uuid)
    """), {"id": user_id}).first()
    return _to_user(row) if row else None


def get_login_data(session: Session, email: str):
    """(user_id, password_hash) o None."""
    return session.execute(
        text("SELECT user_id::text AS user_id, password_hash FROM users WHERE email = :email"),
        {"email": email},
    ).first()


def create_citizen(session: Session, email: str, password_hash: str, display_name: str,
                   wallet: str | None) -> str:
    return session.execute(text("""
        INSERT INTO users (email, password_hash, display_name, account_type, wallet_address)
        VALUES (:email, :hash, :name, 'CITIZEN', :wallet)
        RETURNING user_id::text
    """), {"email": email, "hash": password_hash, "name": display_name, "wallet": wallet}).scalar_one()


def update_user(session: Session, user_id: str, fields: dict) -> None:
    columns = {"displayName": "display_name", "walletAddress": "wallet_address"}
    sets = ", ".join(f"{columns[k]} = :{k}" for k in fields)  # claves de una lista fija
    if sets:
        session.execute(text(f"UPDATE users SET {sets} WHERE user_id = CAST(:id AS uuid)"),
                        {**fields, "id": user_id})


# --- Refresh tokens -------------------------------------------------------------------------

def store_refresh_token(session: Session, token_hash: str, user_id: str) -> None:
    session.execute(text("""
        INSERT INTO refresh_tokens (token_hash, user_id, expires_at)
        VALUES (:h, CAST(:u AS uuid), now() + make_interval(secs => :ttl))
    """), {"h": token_hash, "u": user_id, "ttl": config.REFRESH_TOKEN_TTL})


def get_refresh_token(session: Session, token_hash: str):
    """(user_id, expired, revoked) o None."""
    return session.execute(text("""
        SELECT user_id::text AS user_id, expires_at <= now() AS expired,
               revoked_at IS NOT NULL AS revoked
        FROM refresh_tokens WHERE token_hash = :h
    """), {"h": token_hash}).first()


def revoke_refresh_token(session: Session, token_hash: str) -> bool:
    """Revoca el token si aún no lo estaba. False si otra petición se adelantó (carrera)."""
    return session.execute(text("""
        UPDATE refresh_tokens SET revoked_at = now()
        WHERE token_hash = :h AND revoked_at IS NULL
        RETURNING 1
    """), {"h": token_hash}).first() is not None


def revoke_all_refresh_tokens(session: Session, user_id: str) -> None:
    session.execute(text("""
        UPDATE refresh_tokens SET revoked_at = now()
        WHERE user_id = CAST(:u AS uuid) AND revoked_at IS NULL
    """), {"u": user_id})
