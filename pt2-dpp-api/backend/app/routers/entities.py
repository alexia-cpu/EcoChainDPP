"""tag entities: alta de entidades (ADMIN), datos públicos y DID document (did:web)."""
from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import blockchain, repository as repo
from ..db import get_session
from ..errors import ApiError
from ..schemas import Entity, EntityCreate, EntityUpdate
from ..security.credentials import dpp_vc, entity_did_document, public_key_from_jwk
from ..security.deps import CurrentUser, require_roles

router = APIRouter(prefix="/entities", tags=["entities"])


def _to_entity(row) -> Entity:
    return Entity(entityId=row.entity_id, name=row.name, roles=list(row.roles),
                  registeredId=row.registered_id, did=row.did, ethAddress=row.eth_address,
                  location=row.location, active=row.active, createdAt=row.created_at)


def _existing(session: Session, entity_id: UUID):
    row = repo.get_entity(session, str(entity_id))
    if row is None:
        raise ApiError(404, "Not Found", "La entidad no existe")
    return row


@router.post("", status_code=201, response_model=Entity, response_model_exclude_none=True,
             operation_id="createEntity")
def create_entity(body: EntityCreate, _: CurrentUser = Depends(require_roles("ADMIN")),
                  session: Session = Depends(get_session)) -> Entity:
    # La entidad solo aporta la clave pública; la privada nunca sale de ella.
    try:
        key = public_key_from_jwk(body.publicKeyJwk.model_dump())
    except ValueError:
        raise ApiError(422, "Datos inválidos", "publicKeyJwk no es un punto de la curva secp256k1") from None

    entity_id = str(uuid4())
    try:
        repo.create_entity(
            session, entity_id, body.name, list(body.roles), body.registeredId,
            dpp_vc.did_for_entity(entity_id),
            dpp_vc.public_jwk(key),  # se guarda en forma canónica, derivada de la clave
            dpp_vc.eth_address(key).lower(), body.location,
        )
        # Alta on-chain (cuenta de empresa + emisor de confianza), en la misma transacción
        repo.enqueue_entity_job(session, "REGISTER_ENTITY", entity_id)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "Conflict", "Ya existe una entidad con esa clave pública") from None
    blockchain.kick()
    return _to_entity(repo.get_entity(session, entity_id))


@router.get("/{entity_id}", response_model=Entity, response_model_exclude_none=True,
            operation_id="getEntity")
def get_entity(entity_id: UUID, session: Session = Depends(get_session)) -> Entity:
    return _to_entity(_existing(session, entity_id))


@router.patch("/{entity_id}", response_model=Entity, response_model_exclude_none=True,
              operation_id="updateEntity")
def update_entity(entity_id: UUID, body: EntityUpdate,
                  _: CurrentUser = Depends(require_roles("ADMIN")),
                  session: Session = Depends(get_session)) -> Entity:
    # El DID y la clave no se cambian aquí (EntityUpdate no los admite): cambiar la clave
    # invalidaría las credenciales ya firmadas.
    # Quitar un rol o desactivar tiene efecto inmediato aunque el token del usuario aún lleve los
    # roles antiguos (hasta 15 min): las operaciones que escriben leen roles y estado de la BD.
    fields = body.model_dump(exclude_unset=True)
    before = _existing(session, entity_id)
    repo.update_entity(session, str(entity_id), fields)
    # Desactivar o reactivar también se lleva a la cadena: sin cuenta ni emisor de confianza, el
    # contrato rechaza sus anclajes.
    if "active" in fields and fields["active"] != before.active:
        repo.enqueue_entity_job(session, "REGISTER_ENTITY" if fields["active"] else "DEACTIVATE_ENTITY",
                                str(entity_id))
    session.commit()
    blockchain.kick()
    return _to_entity(repo.get_entity(session, str(entity_id)))


@router.get("/{entity_id}/did.json", operation_id="getEntityDidDocument")
def get_entity_did_document(entity_id: UUID, session: Session = Depends(get_session)) -> JSONResponse:
    # También para entidades inactivas: sus credenciales antiguas se tienen que poder verificar.
    return JSONResponse(entity_did_document(_existing(session, entity_id)),
                        media_type="application/did+json")
