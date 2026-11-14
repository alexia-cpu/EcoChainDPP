"""tag lifecycle: historial del ciclo de vida de un DPP (issue 10). Ver README §5.

Cada evento es un DTE de UNTP (credencial firmada que envuelve un ObjectEvent EPCIS 2.0). Se
devuelve el JWT tal cual, para que cualquiera pueda verificarlo, y el evento ya decodificado,
para mostrarlo. Lectura pública, como el DPP: el historial no contiene datos personales (el
evento de reciclaje identifica el punto limpio, nunca al ciudadano).

Dos orígenes de eventos:
  - POST /dpp/{id}/events: la cadena de suministro (envío, recepción, venta, reutilización),
    firmados por la entidad que actúa.
  - POST /recycling/deposits: el reciclaje, firmado por la plataforma. No se puede subir aquí.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import blockchain, repository as repo
from ..db import get_session
from ..errors import ApiError
from ..schemas import LifecycleEvent
from ..security.credentials import dpp_vc, verify_dte
from ..security.deps import CurrentUser, require_roles
from .dpp import _invalid, credential_body

router = APIRouter(prefix="/dpp", tags=["lifecycle"])

# README §5: (bizStep, disposition) → (evento, estados de origen, estado destino, roles que pueden)
TRANSITIONS = {
    ("shipping", "in_transit"):
        ("SHIPPED", {"MANUFACTURED", "IN_STORE", "REUSED"}, "IN_TRANSIT", {"MANUFACTURER", "LOGISTICS"}),
    ("receiving", "sellable_accessible"):
        ("RECEIVED", {"IN_TRANSIT"}, "IN_STORE", {"RETAILER", "LOGISTICS"}),
    ("retail_selling", "retail_sold"):
        ("SOLD", {"IN_STORE"}, "SOLD", {"RETAILER"}),
    ("https://api.ecochain.local/voc/bizstep/refilling", "active"):
        ("REUSED", {"SOLD"}, "REUSED", {"MANUFACTURER"}),
}
_RECYCLING = ("collecting", "recycled")
_SUPPLY_CHAIN_ROLES = ("MANUFACTURER", "LOGISTICS", "RETAILER")
_CLOCK_SKEW = timedelta(minutes=5)  # margen para relojes algo adelantados


def _to_event(row) -> LifecycleEvent:
    return LifecycleEvent(eventId=row.event_id, dppId=row.dpp_id, type=row.type,
                          actorEntityId=row.actor_entity_id, issuerDid=row.issuer_did,
                          previousStatus=row.previous_status, newStatus=row.new_status,
                          credential=row.credential_jwt, credentialDigest=row.credential_digest,
                          epcisEvent=row.epcis_event, recordedAt=row.recorded_at, txHash=row.tx_hash)


def _actor_of(session: Session, user: CurrentUser):
    """Entidad del usuario, comprobando roles y estado en la BD: el token puede tener hasta 15 min."""
    entity = repo.get_entity(session, user.entity_id) if user.entity_id else None
    if entity is None or not set(_SUPPLY_CHAIN_ROLES) & set(entity.roles):
        raise ApiError(403, "Forbidden", "Tu entidad no participa en la cadena de suministro")
    if not entity.active:
        raise ApiError(403, "Forbidden", "Tu entidad está desactivada")
    return entity


def _single_event(vc: dict, product_id: str) -> dict:
    """El ObjectEvent de la credencial: uno solo, y solo sobre este envase."""
    events = vc.get("credentialSubject")
    if not isinstance(events, list) or len(events) != 1:
        raise _invalid(["La credencial debe contener exactamente un evento"])
    event = events[0]
    # Uno por envase: el digest del JWT es único en la BD, así que un DTE con varios envases
    # solo podría registrarse en uno de ellos y el resto quedaría sin historial.
    if event.get("epcList") != [product_id]:
        raise _invalid(["epcList debe contener solo el productId de este DPP"])
    if "\\u0000" in json.dumps(vc):  # PostgreSQL no admite NUL en text ni en jsonb
        raise _invalid(["La credencial contiene caracteres NUL"])
    return event


def _event_id(event: dict) -> str:
    """eventID urn:uuid:… se reutiliza como id (un mismo evento no entra dos veces); si no, uno nuevo."""
    raw = event["eventID"]
    if raw.lower().startswith("urn:uuid:"):
        try:
            return str(UUID(raw[len("urn:uuid:"):]))
        except ValueError:
            pass
    return str(uuid4())


def _event_time(event: dict, previous) -> datetime:
    try:
        occurred = datetime.fromisoformat(event["eventTime"].replace("Z", "+00:00"))
    except ValueError:
        raise _invalid(["eventTime no es una fecha válida"]) from None
    if occurred.tzinfo is None:
        raise _invalid(["eventTime debe llevar zona horaria"])
    if occurred > datetime.now(timezone.utc) + _CLOCK_SKEW:
        raise _invalid(["eventTime está en el futuro"])
    if previous is not None and occurred < previous:
        raise _invalid(["eventTime es anterior al último evento del DPP"])
    return occurred


@router.get("/{dpp_id}/events", response_model=list[LifecycleEvent], operation_id="listDppEvents")
def list_dpp_events(dpp_id: UUID, session: Session = Depends(get_session)) -> list[LifecycleEvent]:
    if repo.get_dpp(session, str(dpp_id)) is None:
        raise ApiError(404, "Not Found", "El DPP no existe")
    return [_to_event(row) for row in repo.list_lifecycle_events(session, str(dpp_id))]


@router.post("/{dpp_id}/events", status_code=201, response_model=LifecycleEvent, operation_id="addDppEvent")
def add_dpp_event(dpp_id: UUID, user: CurrentUser = Depends(require_roles(*_SUPPLY_CHAIN_ROLES)),
                  jwt: str = Depends(credential_body),
                  session: Session = Depends(get_session)) -> LifecycleEvent:
    actor = _actor_of(session, user)
    # Bloquea el DPP hasta el commit: dos eventos simultáneos no pueden partir del mismo estado.
    dpp = repo.get_dpp(session, str(dpp_id), lock=True)
    if dpp is None:
        raise ApiError(404, "Not Found", "El DPP no existe")

    # 1-2. Credencial válida y firmada por la entidad del usuario
    checks, vc, errors = verify_dte(session, jwt, actor.did)
    if not checks.valid:
        raise _invalid(errors, asdict(checks))
    # 3. Un único ObjectEvent sobre este envase
    event = _single_event(vc, dpp.product_id)

    # 4. Tipo de evento y permiso del rol
    key = (event["bizStep"], event["disposition"])
    if key == _RECYCLING:
        raise ApiError(403, "Forbidden", "El reciclaje solo lo registra POST /recycling/deposits")
    if key not in TRANSITIONS:
        raise _invalid([f"Combinación bizStep/disposition no admitida: {key[0][:100]} / {key[1][:100]}"])
    event_type, sources, target, roles = TRANSITIONS[key]
    granted = roles & set(actor.roles)
    if not granted:
        raise ApiError(403, "Forbidden", f"Tu entidad no puede registrar eventos {event_type}")
    # seguridad.md §2.3: como MANUFACTURER, solo sobre sus DPP (ajeno → 404, anti-IDOR). Si la
    # entidad también tiene un rol de logística o tienda que permite el evento, vale para cualquiera.
    if granted == {"MANUFACTURER"} and dpp.manufacturer_id != actor.entity_id:
        raise ApiError(404, "Not Found", "El DPP no existe")

    # 5. Transición de estado y orden temporal
    if dpp.status not in sources:
        raise ApiError(409, "Conflict", f"Un DPP en estado {dpp.status} no admite el evento {event_type}")
    occurred = _event_time(event, repo.last_event_time(session, dpp.dpp_id))

    event_id = _event_id(event)
    try:
        repo.record_lifecycle_event(session, event_id, dpp.dpp_id, event_type, actor.entity_id, actor.did,
                                    dpp.status, target, jwt, dpp_vc.credential_digest(jwt), event,
                                    occurred, event["readPoint"]["id"])
        repo.enqueue_anchor_event(session, dpp.dpp_id, event_id, event_type)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "Conflict", "Ese evento ya está registrado") from None
    blockchain.kick()
    return next(_to_event(row) for row in repo.list_lifecycle_events(session, dpp.dpp_id)
                if row.event_id == event_id)
