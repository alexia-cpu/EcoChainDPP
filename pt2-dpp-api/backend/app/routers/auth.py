"""tag auth: POST /auth/register, /auth/login, /auth/refresh (públicos). Ver docs/seguridad.md §2.1."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import config, repository as repo
from ..db import get_session
from ..errors import ApiError, unauthorized
from ..schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, User
from ..security.passwords import hash_password, verify_password
from ..security.ratelimit import RateLimiter
from ..security.wallets import new_wallet_address
from ..security.tokens import create_access_token, hash_refresh_token, new_refresh_token

router = APIRouter(prefix="/auth", tags=["auth"])
login_limiter = RateLimiter(config.LOGIN_RATE_LIMIT)


def _issue_tokens(session: Session, user_id: str) -> TokenPair:
    """Crea access + refresh. Los roles se leen de la BD en este momento."""
    user = repo.get_user(session, user_id)
    if user is None:
        raise unauthorized("Usuario inexistente")
    refresh = new_refresh_token()
    repo.store_refresh_token(session, hash_refresh_token(refresh), user_id)
    session.commit()
    return TokenPair(
        accessToken=create_access_token(user.userId, user.roles, user.entityId),
        refreshToken=refresh,
        expiresIn=config.ACCESS_TOKEN_TTL,
    )


@router.post("/register", status_code=201, response_model=User, operation_id="register")
def register(body: RegisterRequest, session: Session = Depends(get_session)) -> User:
    # El registro público solo crea ciudadanos; las cuentas de entidad las crea un ADMIN.
    # Sin walletAddress, se le genera una para recibir los ECO (security/wallets.py).
    wallet = body.walletAddress or new_wallet_address()
    try:
        user_id = repo.create_citizen(session, body.email, hash_password(body.password),
                                      body.displayName, wallet)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "Conflict", "Ya existe una cuenta con ese email") from None
    return repo.get_user(session, user_id)


@router.post("/login", response_model=TokenPair, operation_id="login")
def login(body: LoginRequest, request: Request,
          session: Session = Depends(get_session)) -> TokenPair:
    # Límite por IP y por email, cuente o no el intento como fallido (fuerza bruta y
    # password spraying). Detrás de un proxy, uvicorn ya pone aquí la IP real del cliente si el
    # proxy está en FORWARDED_ALLOW_IPS (config.py); si no, es la del proxy.
    ip = request.client.host if request.client else "?"
    wait = login_limiter.hit(f"ip:{ip}", f"email:{body.email}")
    if wait:
        raise ApiError(429, "Too Many Requests", "Demasiados intentos; espera un poco",
                       {"Retry-After": str(wait)})

    row = repo.get_login_data(session, body.email)
    # Se verifica siempre (aunque el email no exista) y el mensaje es el mismo en los dos casos:
    # así no se puede averiguar qué emails están registrados.
    if not verify_password(row.password_hash if row else None, body.password):
        raise unauthorized("Email o contraseña incorrectos")
    return _issue_tokens(session, row.user_id)


@router.post("/refresh", response_model=TokenPair, operation_id="refreshToken")
def refresh(body: RefreshRequest, session: Session = Depends(get_session)) -> TokenPair:
    token_hash = hash_refresh_token(body.refreshToken)
    row = repo.get_refresh_token(session, token_hash)
    if row is None:
        raise unauthorized("Refresh token no válido")

    # Rotación: cada refresh token sirve UNA vez. Si llega uno ya usado, alguien lo ha robado
    # (o lo usa a la vez que el usuario legítimo): se revocan todas las sesiones del usuario.
    if row.revoked or not repo.revoke_refresh_token(session, token_hash):
        repo.revoke_all_refresh_tokens(session, row.user_id)
        session.commit()
        raise unauthorized("Refresh token ya utilizado: se han cerrado todas las sesiones")
    if row.expired:
        session.commit()
        raise unauthorized("Refresh token caducado")
    return _issue_tokens(session, row.user_id)
