"""tag users: GET/PATCH /users/me y GET /users/me/deposits. El usuario sale SIEMPRE del token, nunca de un parámetro."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import blockchain, repository as repo
from ..db import get_session
from ..errors import unauthorized
from ..pagination import decode_cursor, encode_cursor
from ..schemas import DepositList, UpdateMeRequest, User
from ..security.deps import CurrentUser, get_current_user, require_roles
from .recycling import to_deposit

router = APIRouter(prefix="/users", tags=["users"])


def _me(session: Session, current: CurrentUser) -> User:
    user = repo.get_user(session, current.user_id)
    if user is None:  # token válido de un usuario que ya no existe
        raise unauthorized()
    user.tokenBalance = blockchain.balance_of(user.walletAddress)  # leído de la cadena; null sin red
    return user


@router.get("/me", response_model=User, operation_id="getMe")
def get_me(current: CurrentUser = Depends(get_current_user),
           session: Session = Depends(get_session)) -> User:
    return _me(session, current)


@router.patch("/me", response_model=User, operation_id="updateMe")
def update_me(body: UpdateMeRequest, current: CurrentUser = Depends(get_current_user),
              session: Session = Depends(get_session)) -> User:
    _me(session, current)
    repo.update_user(session, current.user_id, body.model_dump(exclude_unset=True))
    session.commit()
    return _me(session, current)


@router.get("/me/deposits", response_model=DepositList, operation_id="listMyDeposits")
def list_my_deposits(current: CurrentUser = Depends(require_roles("CITIZEN")),
                     limit: int = Query(20, ge=1, le=100),
                     cursor: str | None = Query(None, max_length=500),
                     session: Session = Depends(get_session)) -> DepositList:
    after = decode_cursor(cursor) if cursor else None
    rows = repo.list_citizen_deposits(session, current.user_id, limit + 1, after)
    page = rows[:limit]
    return DepositList(items=[to_deposit(row) for row in page],
                       nextCursor=encode_cursor(page[-1].created_at, page[-1].deposit_id)
                       if len(rows) > limit else None)
