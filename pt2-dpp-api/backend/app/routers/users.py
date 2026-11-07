"""tag users: GET/PATCH /users/me. El usuario sale SIEMPRE del token, nunca de un parámetro."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import repository as repo
from ..db import get_session
from ..errors import unauthorized
from ..schemas import UpdateMeRequest, User
from ..security.deps import CurrentUser, get_current_user

router = APIRouter(prefix="/users", tags=["users"])


def _me(session: Session, current: CurrentUser) -> User:
    user = repo.get_user(session, current.user_id)
    if user is None:  # token válido de un usuario que ya no existe
        raise unauthorized()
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
