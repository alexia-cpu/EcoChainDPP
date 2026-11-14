"""tag recycling: sesiones y depósitos en el punto limpio (docs/interfaces.md §1).

"El ML informa y la API decide": el nodo del punto limpio envía el QR y la clasificación, y aquí
se cruzan con el DPP firmado. Un rechazo no es un error HTTP: es un depósito REJECTED (201) que se
guarda para auditoría. Al aceptar, en una sola transacción: depósito, DPP en RECYCLED y DTE firmado
por la plataforma.

La recompensa depende del material del DPP (config.REWARD_BY_MATERIAL) y va a la wallet del
ciudadano. La blockchain va aparte (app/blockchain.py): el depósito se responde con la recompensa en
PENDING, y pasa a CONFIRMED (con txHash) o FAILED cuando la cola la envía con recordRecycling.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import blockchain, config, repository as repo
from ..db import get_session
from ..errors import ApiError
from ..schemas import Deposit, DepositCreate, MLClassification, RecyclingSession, RecyclingSessionCreate, Reward
from ..security.credentials import dpp_vc, issue_recycling_dte, verify_dpp
from ..security.deps import CurrentUser, get_current_user, require_roles

router = APIRouter(prefix="/recycling", tags=["recycling"])

# characteristics.packagingType del DPP → clase del modelo de PT1 (docs/interfaces.md §1).
# OTHER no está a propósito: no tiene categoría y nunca coincide.
PACKAGING_TO_MATERIAL = {
    "PET_BOTTLE_CLEAR": "plastic",
    "PET_BOTTLE_COLORED": "plastic",
    "HDPE_BOTTLE": "plastic",
    "ALUMINIUM_CAN": "metal",
    "STEEL_CAN": "metal",
    "GLASS_BOTTLE": "glass",
    "LIQUID_CARTON": "cardboard",
    "BATTERY": "battery",
    "CLOTHING": "clothes",
}


def to_deposit(row) -> Deposit:
    reward = None
    if row.reward_status is not None:
        reward = Reward(status=row.reward_status, amount=str(row.reward_amount), txHash=row.reward_tx_hash)
    return Deposit(
        depositId=row.deposit_id, productId=row.product_id, dppId=row.dpp_id, citizenId=row.citizen_id,
        pointId=row.point_id, result=row.result, reasons=row.reasons,
        classification=MLClassification(materialCategory=row.ml_type, confidence=float(row.ml_confidence),
                                        modelVersion=row.ml_model),
        reward=reward, createdAt=row.created_at,
    )


# --- Sesiones -------------------------------------------------------------------------------------

@router.post("/sessions", status_code=201, response_model=RecyclingSession,
             operation_id="openRecyclingSession")
def open_session(body: RecyclingSessionCreate, user: CurrentUser = Depends(require_roles("CITIZEN")),
                 session: Session = Depends(get_session)) -> RecyclingSession:
    point = repo.get_entity(session, str(body.pointId))
    if point is None or "RECYCLING_POINT" not in point.roles or not point.active:
        raise ApiError(404, "Not Found", "El punto limpio no existe")
    repo.release_expired_session(session, user.user_id)
    try:
        row = repo.create_recycling_session(session, user.user_id, point.entity_id)
        session.commit()
    except IntegrityError:
        session.rollback()
        # Se devuelve el id: si la web app lo ha perdido, puede cerrarla en vez de esperar a que caduque.
        raise ApiError(409, "Conflict", "Ya tienes una sesión de reciclaje abierta",
                       sessionId=repo.get_open_session_id(session, user.user_id)) from None
    return RecyclingSession(sessionId=row.session_id, pointId=row.point_id, expiresAt=row.expires_at)


@router.delete("/sessions/{session_id}", status_code=204, operation_id="closeRecyclingSession")
def close_session(session_id: UUID, user: CurrentUser = Depends(require_roles("CITIZEN")),
                  session: Session = Depends(get_session)) -> Response:
    if not repo.close_recycling_session(session, str(session_id), user.user_id):
        raise ApiError(404, "Not Found", "La sesión no existe")
    session.commit()
    return Response(status_code=204)


# --- Depósitos ------------------------------------------------------------------------------------

def _point_of(session: Session, user: CurrentUser):
    """Entidad del usuario, comprobando rol y estado en la BD: el token puede tener hasta 15 min."""
    entity = repo.get_entity(session, user.entity_id) if user.entity_id else None
    if entity is None or "RECYCLING_POINT" not in entity.roles or not entity.active:
        raise ApiError(403, "Forbidden", "Tu entidad no puede registrar depósitos")
    return entity


def _stored_confidence(confidence: float) -> Decimal:
    """Como queda en la BD, NUMERIC(5,4)."""
    return Decimal(str(confidence)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _replay(row, body: DepositCreate, point) -> Deposit:
    """Reintento con la misma Idempotency-Key: el mismo depósito, sin volver a evaluar nada.

    Si la clave se usó con otros datos (o la usó otro punto) es un error del cliente: devolver aquel
    depósito sería decirle que se ha registrado algo que no ha enviado, o enseñarle uno ajeno.
    """
    same = (row.point_id == point.entity_id
            and row.product_id == body.productId and row.image_ref == body.imageRef
            and row.ml_type == body.classification.materialCategory
            and row.ml_confidence == _stored_confidence(body.classification.confidence)
            and row.ml_model == body.classification.modelVersion)
    if not same:
        raise ApiError(422, "Datos inválidos", "Esa Idempotency-Key ya se usó con otros datos")
    return to_deposit(row)


def _citizen_session(session: Session, point):
    """La sesión abierta en este punto: dice de quién es el envase y a quién va la recompensa.

    El punto no envía ningún id de sesión (seguridad.md §4). Con dos abiertas no se puede saber de
    qué ciudadano es el envase, y antes que dar los tokens a quien no toca, no se registra nada.
    """
    sessions = repo.get_open_sessions_at_point(session, point.entity_id)
    if not sessions:
        raise ApiError(409, "Conflict", "No hay ninguna sesión de reciclaje abierta en este punto",
                       code="NO_OPEN_SESSION")
    if len(sessions) > 1:
        raise ApiError(409, "Conflict", "Hay más de una sesión de reciclaje abierta en este punto",
                       code="MULTIPLE_OPEN_SESSIONS")
    return sessions[0]


def _review(session: Session, body: DepositCreate) -> tuple[list[str], object | None]:
    """Las reglas de POST /recycling/deposits: (motivos de rechazo, DPP). Se acumulan todos los motivos.

    Bloquea el DPP hasta el commit: de dos depósitos simultáneos del mismo envase, el segundo espera
    y ya ve RECYCLED (ALREADY_RECYCLED). El índice one_accepted_deposit_per_dpp es la última defensa.
    """
    classification = body.classification
    reasons = []
    dpp_id = repo.get_dpp_id_by_product(session, body.productId)
    dpp = repo.get_dpp(session, dpp_id, lock=True) if dpp_id else None
    if dpp is None:
        reasons.append("DPP_NOT_FOUND")
    else:
        manufacturer = repo.get_entity(session, dpp.manufacturer_id)
        checks, _vc, _errors = verify_dpp(session, dpp.credential_jwt, manufacturer.did)
        if not checks.valid:
            reasons.append("CREDENTIAL_INVALID")
        if not manufacturer.active:
            reasons.append("MANUFACTURER_INACTIVE")
        if dpp.status == "RECYCLED":
            reasons.append("ALREADY_RECYCLED")
        characteristics = dpp.document["credentialSubject"]["characteristics"]
        if PACKAGING_TO_MATERIAL.get(characteristics["packagingType"]) != classification.materialCategory:
            reasons.append("TYPE_MISMATCH")
    if classification.confidence < config.ML_CONFIDENCE_THRESHOLD:
        reasons.append("LOW_CONFIDENCE")
    if dpp is not None and characteristics["recyclable"] is not True:
        reasons.append("NOT_RECYCLABLE")
    return reasons, dpp


def _reward_amount(dpp) -> int:
    """ECO según el material del DPP firmado (no el del ML: así no se sube la recompensa engañando
    a la cámara). Solo se llama si se acepta, y entonces el material ya ha coincidido con la tabla."""
    packaging = dpp.document["credentialSubject"]["characteristics"]["packagingType"]
    return config.REWARD_BY_MATERIAL[PACKAGING_TO_MATERIAL[packaging]]


@router.post("/deposits", status_code=201, response_model=Deposit, operation_id="createDeposit")
def create_deposit(body: DepositCreate, idempotency_key: UUID = Header(alias="Idempotency-Key"),
                   user: CurrentUser = Depends(require_roles("RECYCLING_POINT")),
                   session: Session = Depends(get_session)) -> Deposit:
    point = _point_of(session, user)
    key = str(idempotency_key)
    existing = repo.get_deposit_by_key(session, key)
    if existing is not None:
        return _replay(existing, body, point)

    citizen_session = _citizen_session(session, point)
    reasons, dpp = _review(session, body)
    accepted = not reasons
    if accepted and not config.PLATFORM_PRIVATE_JWK:
        raise ApiError(503, "Service Unavailable", "La plataforma no tiene clave para firmar el reciclaje")

    classification = body.classification
    try:
        deposit_id = repo.create_deposit(
            session, key, citizen_session.session_id, body.productId, dpp.dpp_id if dpp else None,
            citizen_session.citizen_id, point.entity_id, "ACCEPTED" if accepted else "REJECTED", reasons,
            classification.materialCategory, _stored_confidence(classification.confidence),
            classification.modelVersion, body.imageRef,
            "PENDING" if accepted else None, _reward_amount(dpp) if accepted else None,
        )
        if accepted:
            event_id = str(uuid4())
            jwt, event = issue_recycling_dte(event_id, dpp.dpp_id, body.productId, point.did)
            repo.record_recycling(session, event_id, dpp.dpp_id, point.entity_id, dpp_vc.PLATFORM_DID,
                                  dpp.status, jwt, dpp_vc.credential_digest(jwt), event,
                                  event["eventTime"], event["readPoint"]["id"])
            # A la cadena, en este orden: el DTE de reciclaje (firmado por la plataforma) y la recompensa
            repo.enqueue_anchor_event(session, dpp.dpp_id, event_id, "RECYCLED")
            repo.enqueue_record_recycling(session, dpp.dpp_id, deposit_id)
        session.commit()
    except IntegrityError:
        # Dos reintentos simultáneos con la misma clave: el que llega segundo devuelve el del primero.
        session.rollback()
        existing = repo.get_deposit_by_key(session, key)
        if existing is None:
            raise
        return _replay(existing, body, point)
    if accepted:
        blockchain.kick()
    return to_deposit(repo.get_deposit(session, deposit_id))


@router.get("/deposits/{deposit_id}", response_model=Deposit, operation_id="getDeposit")
def get_deposit(deposit_id: UUID, user: CurrentUser = Depends(get_current_user),
                session: Session = Depends(get_session)) -> Deposit:
    row = repo.get_deposit(session, str(deposit_id))
    allowed = row is not None and (row.citizen_id == user.user_id or row.point_id == user.entity_id
                                   or "ADMIN" in user.roles)
    if not allowed:
        raise ApiError(404, "Not Found", "El depósito no existe")  # ajeno → 404 (anti-IDOR)
    return to_deposit(row)
