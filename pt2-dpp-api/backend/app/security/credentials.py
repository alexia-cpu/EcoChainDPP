"""Verificación de credenciales en la API (docs/seguridad.md §1.4).

Reutiliza tools/dpp_vc.py (una sola implementación de la criptografía, la misma que usa el script
de firma) y le aporta lo que depende de la API: de dónde salen las claves públicas (tabla entities,
sin peticiones HTTP) y la defensa frente a credenciales con una estructura hostil.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .. import config, repository as repo

# pt2-dpp-api/tools (en la imagen, /app/tools): dpp_vc.py no es un paquete instalable
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))

import dpp_vc  # noqa: E402

DPP_SCHEMA = json.loads(dpp_vc.DEFAULT_SCHEMA.read_text(encoding="utf-8"))
DTE_SCHEMA = json.loads(dpp_vc.DTE_SCHEMA.read_text(encoding="utf-8"))
_ENTITY_DID_PREFIX = dpp_vc.did_for_entity("")
_MAX_ERROR_LENGTH = 300  # los mensajes de jsonschema copian el valor recibido


def public_key_from_jwk(jwk: dict):
    """Clave pública de un JWK. ValueError si el punto no está en la curva secp256k1."""
    return dpp_vc.key_from_jwk(jwk)


def entity_did_document(entity) -> dict:
    return dpp_vc.did_document(entity.did, dpp_vc.key_from_jwk(entity.public_jwk))


def _platform_key():
    return dpp_vc.key_from_jwk(json.loads(config.PLATFORM_PRIVATE_JWK))


def platform_did_document() -> dict | None:
    """DID document de la plataforma (solo la parte pública). None si no hay clave configurada."""
    if not config.PLATFORM_PRIVATE_JWK:
        return None
    return dpp_vc.did_document(dpp_vc.PLATFORM_DID, _platform_key().public_key())


def check_platform_key() -> None:
    """Falla al arrancar si la clave está configurada pero no es válida."""
    if not config.PLATFORM_PRIVATE_JWK:
        return
    try:
        key = _platform_key()
        key.private_numbers()  # si el JWK no lleva "d", es una clave pública y esto falla
    except Exception:  # sin encadenar la excepción: no debe acabar en los logs nada de la clave
        raise RuntimeError("PLATFORM_PRIVATE_JWK no es un JWK privado secp256k1 válido") from None


def issue_recycling_dte(event_id: str, dpp_id: str, product_id: str, point_did: str) -> tuple[str, dict]:
    """DTE de reciclaje firmado por la plataforma, que es quien valida el depósito (seguridad.md §1.1).

    Devuelve (JWT, ObjectEvent). Requiere PLATFORM_PRIVATE_JWK. La forma es la de
    examples/dte-recycled-example.vc.json y cumple schemas/dte.schema.json.
    """
    now = datetime.now(timezone.utc).replace(microsecond=0)
    event = {
        "type": "ObjectEvent",
        "eventID": f"urn:uuid:{event_id}",
        "eventTime": now.isoformat(),
        "eventTimeZoneOffset": "+00:00",
        "epcList": [product_id],
        "action": "DELETE",
        "bizStep": "collecting",
        "disposition": "recycled",
        "readPoint": {"id": point_did},
        "destinationList": [{"type": "possessing_party", "destination": point_did}],
    }
    vc = {
        "@context": ["https://www.w3.org/ns/credentials/v2",
                     "https://vocabulary.uncefact.org/untp/0.8.0/context/",
                     "https://ref.gs1.org/standards/epcis/2.0.0/epcis-context.jsonld"],
        "type": ["DigitalTraceabilityEvent", "VerifiableCredential"],
        "id": f"https://{dpp_vc.DID_HOST}/v1/dpp/{dpp_id}/events/{event_id}",
        "name": f"Reciclaje del envase {dpp_id} en punto limpio",
        "issuer": {"type": ["Party"], "id": dpp_vc.PLATFORM_DID, "name": "EcoChain DPP (plataforma)"},
        "validFrom": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "credentialSubject": [event],
    }
    return dpp_vc.issue_vc(vc, _platform_key(), f"{dpp_vc.PLATFORM_DID}#key-1"), event


def _entity_id_from_did(did: str) -> str | None:
    """Solo los DID de entidad con un UUID canónico llegan a la BD (fuera bytes NUL y similares)."""
    if not did.startswith(_ENTITY_DID_PREFIX):
        return None
    candidate = did[len(_ENTITY_DID_PREFIX):]
    try:
        return candidate if str(UUID(candidate)) == candidate else None
    except ValueError:
        return None


def _verify(session: Session, jwt: str, expected_issuer: str | None, verifier, schema: dict, checks_cls):
    """Devuelve (checks, vc | None, errores). Una credencial mala nunca lanza excepción.

    Un fallo de la BD sí se propaga (→ 500): no es lo mismo "el DID no existe" que "no lo he
    podido consultar", y su mensaje, con el SQL, no debe acabar en la lista de errores.
    """
    db_failure: list[SQLAlchemyError] = []

    def resolve(did: str) -> dict:
        entity_id = _entity_id_from_did(did)
        if entity_id is None:
            raise LookupError("DID desconocido")
        try:
            entity = repo.get_entity(session, entity_id)
        except SQLAlchemyError as exc:
            db_failure.append(exc)
            raise LookupError("DID no disponible") from None
        if entity is None:
            raise LookupError("DID desconocido")
        return entity_did_document(entity)

    try:
        checks, vc, errors = verifier(jwt, resolve, schema, expected_issuer)
    except Exception:
        # dpp_vc da por hecho que el JSON tiene la forma esperada, y aquí llega lo que mande
        # cualquiera: {"credentialSubject": "x"}, massFraction de texto, kid numérico...
        if db_failure:
            raise db_failure[0] from None
        return checks_cls(), None, ["La credencial no tiene la estructura esperada"]
    if db_failure:
        raise db_failure[0]
    return checks, vc, [e[:_MAX_ERROR_LENGTH] for e in errors]


def verify_dpp(session: Session, jwt: str, expected_issuer: str | None):
    """Verifica un DPP (seguridad.md §1.2). Ver _verify."""
    return _verify(session, jwt, expected_issuer, dpp_vc.verify_vc_jwt, DPP_SCHEMA, dpp_vc.Checks)


def verify_dte(session: Session, jwt: str, expected_issuer: str):
    """Verifica un evento de trazabilidad (DTE) que sube una entidad. Ver _verify.

    Solo se resuelven DID de entidad: un DTE firmado por la plataforma (reciclaje) no se puede
    subir desde fuera, porque _entity_id_from_did no reconoce su DID.
    """
    return _verify(session, jwt, expected_issuer, dpp_vc.verify_dte_jwt, DTE_SCHEMA, dpp_vc.DteChecks)
