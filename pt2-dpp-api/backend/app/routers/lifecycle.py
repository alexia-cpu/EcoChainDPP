"""tag lifecycle: historial del ciclo de vida de un DPP (issue 10). Ver README §5.

Cada evento es un DTE de UNTP (credencial firmada que envuelve un ObjectEvent EPCIS 2.0). Se
devuelve el JWT tal cual, para que cualquiera pueda verificarlo, y el evento ya decodificado,
para mostrarlo. Lectura pública, como el DPP: el historial no contiene datos personales (el
evento de reciclaje identifica el punto limpio, nunca al ciudadano).

De momento solo hay GET: los eventos que existen son los de reciclaje, que genera
POST /recycling/deposits. Falta POST /dpp/{id}/events (cadena de suministro).
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import repository as repo
from ..db import get_session
from ..errors import ApiError
from ..schemas import LifecycleEvent

router = APIRouter(prefix="/dpp", tags=["lifecycle"])


@router.get("/{dpp_id}/events", response_model=list[LifecycleEvent], operation_id="listDppEvents")
def list_dpp_events(dpp_id: UUID, session: Session = Depends(get_session)) -> list[LifecycleEvent]:
    if repo.get_dpp(session, str(dpp_id)) is None:
        raise ApiError(404, "Not Found", "El DPP no existe")
    return [LifecycleEvent(eventId=row.event_id, dppId=row.dpp_id, type=row.type,
                           actorEntityId=row.actor_entity_id, issuerDid=row.issuer_did,
                           previousStatus=row.previous_status, newStatus=row.new_status,
                           credential=row.credential_jwt, credentialDigest=row.credential_digest,
                           epcisEvent=row.epcis_event, recordedAt=row.recorded_at, txHash=row.tx_hash)
            for row in repo.list_lifecycle_events(session, str(dpp_id))]
