"""tag dpp: registrar, consultar, versionar y verificar DPP (issue 9). Ver docs/seguridad.md §1.

El JWT de la credencial se guarda y se sirve byte a byte: nunca se vuelve a serializar, porque
eso rompería la firma. "Actualizar" un DPP es añadir una versión nueva firmada; el estado del
ciclo de vida va aparte (eventos DTE, issue 10) y queda fuera de la credencial.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import blockchain, config, repository as repo
from ..db import get_session
from ..errors import ApiError
from ..pagination import decode_cursor, encode_cursor
from ..schemas import (DPPList, DPPRecord, DPPVersionSummary, LifecycleStatus, VerificationChecks,
                       VerificationResult)
from ..security.credentials import dpp_vc, verify_dpp
from ..security.deps import CurrentUser, require_roles

router = APIRouter(prefix="/dpp", tags=["dpp"])

VC_JWT = "application/vc+jwt"
_JWT_PATTERN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_ENTITY_ROLES = ("MANUFACTURER", "LOGISTICS", "RETAILER", "RECYCLING_POINT")


# --- Lectura y validación de la credencial recibida -------------------------------------------

def _invalid(errors: list[str], checks: dict | None = None) -> ApiError:
    failed = [name for name, ok in (checks or {}).items() if not ok]
    detail = f"Comprobaciones fallidas: {', '.join(failed)}" if failed else "; ".join(errors)
    return ApiError(400, "Credencial inválida", detail, checks=checks or {}, errors=errors)


async def credential_body(request: Request) -> str:
    """El cuerpo es el JWT tal cual: ni espacios ni saltos de línea (cambiarían el digest)."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != VC_JWT:
        raise ApiError(415, "Unsupported Media Type", f"El cuerpo debe ser {VC_JWT}")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > config.MAX_CREDENTIAL_BYTES:
            raise _invalid(["La credencial es demasiado grande"])
    if not _JWT_PATTERN.fullmatch(body.decode("latin-1")):
        raise _invalid(["El cuerpo no es un JWS compacto"])
    return body.decode("ascii")


@dataclass(frozen=True)
class _DppFields:
    """Lo que se copia de la credencial a la BD."""
    dpp_id: str
    product_id: str
    issuer_did: str
    batch_number: str
    packaging_type: str
    valid_from: datetime


def _extract_fields(vc: dict) -> _DppFields:
    subject = vc["credentialSubject"]
    try:
        fields = _DppFields(
            dpp_id=str(UUID(subject["itemNumber"])),
            product_id=subject["id"],
            issuer_did=vc["issuer"]["id"],
            batch_number=subject["batchNumber"],
            packaging_type=subject["characteristics"]["packagingType"],
            valid_from=datetime.fromisoformat(vc["validFrom"].replace("Z", "+00:00")),
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        raise _invalid(["Faltan campos obligatorios de la credencial"]) from None
    if fields.product_id != f"{config.ID_BASE_URL}/dpp/{fields.dpp_id}":
        raise _invalid([f"credentialSubject.id tiene que ser {config.ID_BASE_URL}/dpp/{{itemNumber}}"])
    if "\\u0000" in json.dumps(vc):  # PostgreSQL no admite NUL en text ni en jsonb
        raise _invalid(["La credencial contiene caracteres NUL"])
    return fields


def _verified_fields(session: Session, jwt: str, manufacturer) -> tuple[dict, _DppFields]:
    """Pipeline completo de seguridad.md §1.2 para una credencial que sube un fabricante."""
    checks, vc, errors = verify_dpp(session, jwt, manufacturer.did)
    if not manufacturer.active:
        errors = [*errors, "La entidad fabricante está desactivada"]
    report = {**asdict(checks), "manufacturerActive": manufacturer.active}
    if not all(report.values()):
        raise _invalid(errors, report)
    return vc, _extract_fields(vc)


def _manufacturer_of(session: Session, user: CurrentUser):
    """Entidad del usuario, comprobando el rol en la BD: el del token puede tener hasta 15 min."""
    entity = repo.get_entity(session, user.entity_id) if user.entity_id else None
    if entity is None or "MANUFACTURER" not in entity.roles:
        raise ApiError(403, "Forbidden", "Tu entidad no tiene el rol MANUFACTURER")
    return entity


# --- Respuestas -------------------------------------------------------------------------------

def _to_record(row) -> DPPRecord:
    return DPPRecord(dppId=row.dpp_id, productId=row.product_id, version=row.version,
                     credential=row.credential_jwt, credentialDigest=row.credential_digest,
                     decoded=row.document, status=row.status, anchorTxHash=row.anchor_tx_hash,
                     createdAt=row.created_at, updatedAt=row.updated_at)


def _wants_jwt(accept: str) -> bool:
    """¿Pide el JWT original? Por defecto JSON (también para */* y para un navegador)."""
    weights: dict[str, float] = {}
    for item in accept.split(","):
        media, *params = (part.strip() for part in item.split(";"))
        quality = 1.0
        for param in params:
            if param.startswith("q="):
                try:
                    quality = float(param[2:])
                except ValueError:
                    quality = 0.0
        weights[media.lower()] = quality
    jwt_weight = weights.get(VC_JWT, 0.0)
    return jwt_weight > 0 and jwt_weight >= weights.get("application/json", 0.0)


def _existing_dpp(session: Session, dpp_id: UUID):
    row = repo.get_dpp(session, str(dpp_id))
    if row is None:
        raise ApiError(404, "Not Found", "El DPP no existe")
    return row


# --- Endpoints --------------------------------------------------------------------------------

@router.post("", status_code=201, response_model=DPPRecord, operation_id="registerDpp")
def register_dpp(response: Response, user: CurrentUser = Depends(require_roles("MANUFACTURER")),
                 jwt: str = Depends(credential_body),
                 session: Session = Depends(get_session)) -> DPPRecord:
    manufacturer = _manufacturer_of(session, user)
    vc, fields = _verified_fields(session, jwt, manufacturer)
    try:
        repo.create_dpp(session, fields.dpp_id, fields.product_id, manufacturer.entity_id,
                        fields.batch_number, fields.packaging_type)
        repo.add_credential(session, fields.dpp_id, 1, fields.issuer_did, jwt,
                            dpp_vc.credential_digest(jwt), vc, fields.valid_from)
        repo.enqueue_anchor_credential(session, fields.dpp_id, 1)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "Conflict", "Ya existe un DPP para ese envase") from None
    blockchain.kick()
    response.headers["Location"] = f"/v1/dpp/{fields.dpp_id}"
    return _to_record(repo.get_dpp(session, fields.dpp_id))


@router.get("", response_model=DPPList, operation_id="listDpps")
def list_dpps(
    user: CurrentUser = Depends(require_roles(*_ENTITY_ROLES, "ADMIN")),
    batch_number: str | None = Query(None, alias="batchNumber", max_length=64, pattern=r"^[^\x00]*$"),
    status: LifecycleStatus | None = None,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None, max_length=500),
    session: Session = Depends(get_session),
) -> DPPList:
    # Un fabricante "puro" solo ve lo suyo. Una entidad con varios roles suma los permisos de
    # todos (seguridad.md §2.3): un fabricante que también es logística ve todos los DPP.
    only_own = user.roles == {"MANUFACTURER"}
    after = decode_cursor(cursor) if cursor else None
    rows = repo.list_dpps(session, limit + 1, user.entity_id if only_own else None,
                          batch_number, status, after)
    page = rows[:limit]
    return DPPList(items=[_to_record(row) for row in page],
                   nextCursor=encode_cursor(page[-1].created_at, page[-1].dpp_id) if len(rows) > limit else None)


@router.get("/{dpp_id}", response_model=DPPRecord, operation_id="getDpp")
def get_dpp(dpp_id: UUID, request: Request, response: Response,
            session: Session = Depends(get_session)):
    row = _existing_dpp(session, dpp_id)
    if _wants_jwt(request.headers.get("accept", "")):
        return Response(row.credential_jwt, media_type=VC_JWT, headers={"Vary": "Accept"})
    response.headers["Vary"] = "Accept"
    return _to_record(row)


@router.post("/{dpp_id}/versions", status_code=201, response_model=DPPRecord,
             operation_id="addDppVersion")
def add_dpp_version(dpp_id: UUID, response: Response,
                    user: CurrentUser = Depends(require_roles("MANUFACTURER")),
                    jwt: str = Depends(credential_body),
                    session: Session = Depends(get_session)) -> DPPRecord:
    manufacturer = _manufacturer_of(session, user)
    # Bloquea el DPP: dos versiones simultáneas no pueden llevar el mismo número.
    current = repo.get_dpp(session, str(dpp_id), lock=True)
    if current is None or current.manufacturer_id != manufacturer.entity_id:
        raise ApiError(404, "Not Found", "El DPP no existe")  # ajeno → 404 (anti-IDOR)
    if current.status == "RECYCLED":
        raise ApiError(409, "Conflict", "Un DPP reciclado no admite versiones nuevas")

    vc, fields = _verified_fields(session, jwt, manufacturer)
    if fields.product_id != current.product_id:
        raise _invalid(["La credencial no corresponde a este DPP"])
    if fields.valid_from <= current.valid_from:
        raise _invalid(["validFrom debe ser posterior al de la versión vigente"])

    version = current.version + 1
    try:
        repo.supersede_current_credential(session, fields.dpp_id)
        repo.add_credential(session, fields.dpp_id, version, fields.issuer_did, jwt,
                            dpp_vc.credential_digest(jwt), vc, fields.valid_from)
        repo.set_current_version(session, fields.dpp_id, version, fields.batch_number,
                                 fields.packaging_type)
        repo.enqueue_anchor_credential(session, fields.dpp_id, version)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "Conflict", "Esa credencial ya está registrada") from None
    blockchain.kick()
    response.headers["Location"] = f"/v1/dpp/{fields.dpp_id}/versions/{version}"
    return _to_record(repo.get_dpp(session, fields.dpp_id))


@router.get("/{dpp_id}/versions", response_model=list[DPPVersionSummary],
            operation_id="listDppVersions")
def list_dpp_versions(dpp_id: UUID, session: Session = Depends(get_session)) -> list[DPPVersionSummary]:
    _existing_dpp(session, dpp_id)
    return [DPPVersionSummary(version=row.version, credentialDigest=row.credential_digest,
                              validFrom=row.valid_from, createdAt=row.created_at,
                              supersededAt=row.superseded_at, anchorTxHash=row.anchor_tx_hash)
            for row in repo.list_dpp_versions(session, str(dpp_id))]


@router.get("/{dpp_id}/versions/{version}", operation_id="getDppVersion",
            response_class=Response, responses={200: {"content": {VC_JWT: {}}}})
def get_dpp_version(dpp_id: UUID, version: int = Path(ge=1, le=2_147_483_647),
                    session: Session = Depends(get_session)) -> Response:
    jwt = repo.get_credential_jwt(session, str(dpp_id), version)
    if jwt is None:
        raise ApiError(404, "Not Found", "Esa versión no existe")
    return Response(jwt, media_type=VC_JWT)


@router.post("/{dpp_id}/verify", response_model=VerificationResult, operation_id="verifyDpp")
def verify(dpp_id: UUID, _: CurrentUser = Depends(require_roles("RECYCLING_POINT", "ADMIN")),
           session: Session = Depends(get_session)) -> VerificationResult:
    row = _existing_dpp(session, dpp_id)
    manufacturer = repo.get_entity(session, row.manufacturer_id)
    checks, _vc, errors = verify_dpp(session, row.credential_jwt, manufacturer.did)
    if not manufacturer.active:
        errors = [*errors, "La entidad fabricante está desactivada"]
    # ¿El digest anclado en la cadena es el de este JWT? null si aún no está anclado o no hay red.
    on_chain = blockchain.anchor_matches(session, row.dpp_id, row.version, row.product_id, row.credential_jwt)
    report = VerificationChecks(**asdict(checks), manufacturerActive=manufacturer.active,
                                onChainAnchorMatches=on_chain)
    return VerificationResult(dppId=row.dpp_id, valid=checks.valid and manufacturer.active,
                              checks=report, errors=errors)
