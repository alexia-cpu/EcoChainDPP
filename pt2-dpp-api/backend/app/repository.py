"""Consultas SQL de usuarios, refresh tokens, entidades, DPP y reciclaje.

Se usa SQL directo (SQLAlchemy Core + text) porque el esquema vive en db/schema.sql: así no
hay una segunda definición de las tablas que mantener. Los valores siempre van como
parámetros (:nombre), nunca concatenados: sin inyección SQL.
"""
from __future__ import annotations

import json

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


# --- Entidades --------------------------------------------------------------------------------

_ENTITY_COLUMNS = """
    entity_id::text AS entity_id, name, roles::text[] AS roles, registered_id, did, public_jwk,
    eth_address, location, active, created_at
"""


def create_entity(session: Session, entity_id: str, name: str, roles: list[str],
                  registered_id: str | None, did: str, public_jwk: dict, eth_address: str,
                  location: str | None) -> None:
    session.execute(text("""
        INSERT INTO entities (entity_id, name, roles, registered_id, did, public_jwk, eth_address, location)
        VALUES (CAST(:id AS uuid), :name, CAST(:roles AS entity_role[]), :registered_id, :did,
                CAST(:jwk AS jsonb), :eth, :location)
    """), {"id": entity_id, "name": name, "roles": roles, "registered_id": registered_id,
           "did": did, "jwk": json.dumps(public_jwk), "eth": eth_address, "location": location})


def update_entity(session: Session, entity_id: str, fields: dict) -> bool:
    """Cambia los campos dados (nombres del contrato). False si la entidad no existe."""
    columns = {"name": "name", "roles": "roles", "location": "location", "active": "active"}
    # Claves de una lista fija (nunca texto del cliente en el SQL); roles necesita el CAST al enum.
    sets = ", ".join(f"{columns[k]} = CAST(:roles AS entity_role[])" if k == "roles"
                     else f"{columns[k]} = :{k}" for k in fields)
    result = session.execute(
        text(f"UPDATE entities SET {sets} WHERE entity_id = CAST(:id AS uuid)"),
        {**fields, "id": entity_id})
    return result.rowcount == 1


def get_entity(session: Session, entity_id: str):
    return session.execute(
        text(f"SELECT {_ENTITY_COLUMNS} FROM entities WHERE entity_id = CAST(:id AS uuid)"),
        {"id": entity_id},
    ).first()


# --- DPP: identidad y estado (dpps) + credenciales firmadas (dpp_credentials) -----------------

_DPP_SELECT = """
    SELECT d.dpp_id::text AS dpp_id, d.product_id, d.manufacturer_id::text AS manufacturer_id,
           d.status::text AS status, d.current_version AS version, d.created_at, d.updated_at,
           c.credential_jwt, c.credential_digest, c.document, c.anchor_tx_hash, c.valid_from
    FROM dpps d
    JOIN dpp_credentials c ON c.dpp_id = d.dpp_id AND c.superseded_at IS NULL
"""


def get_dpp(session: Session, dpp_id: str, lock: bool = False):
    """DPP con su versión vigente. lock=True bloquea el DPP hasta el commit (crear una versión).

    El bloqueo va en su propia sentencia: con un único SELECT ... JOIN ... FOR UPDATE, quien espera
    al bloqueo vería después la credencial vigente de ANTES de esperar. Una sentencia nueva la lee
    actualizada.
    """
    if lock:
        session.execute(text("SELECT 1 FROM dpps WHERE dpp_id = CAST(:id AS uuid) FOR UPDATE"), {"id": dpp_id})
    return session.execute(text(f"{_DPP_SELECT} WHERE d.dpp_id = CAST(:id AS uuid)"), {"id": dpp_id}).first()


def list_dpps(session: Session, limit: int, manufacturer_id: str | None = None,
              batch_number: str | None = None, status: str | None = None,
              after: tuple[str, str] | None = None) -> list:
    """Más recientes primero. `after` = (created_at, dpp_id) del último elemento de la página anterior."""
    filters, params = [], {"limit": limit}
    if manufacturer_id is not None:
        filters.append("d.manufacturer_id = CAST(:manufacturer AS uuid)")
        params["manufacturer"] = manufacturer_id
    if batch_number is not None:
        filters.append("d.batch_number = :batch")
        params["batch"] = batch_number
    if status is not None:
        filters.append("d.status = CAST(:status AS lifecycle_status)")
        params["status"] = status
    if after is not None:
        filters.append("(d.created_at, d.dpp_id) < (CAST(:after_ts AS timestamptz), CAST(:after_id AS uuid))")
        params["after_ts"], params["after_id"] = after
    where = f"WHERE {' AND '.join(filters)}" if filters else ""  # condiciones de una lista fija
    return list(session.execute(
        text(f"{_DPP_SELECT} {where} ORDER BY d.created_at DESC, d.dpp_id DESC LIMIT :limit"), params,
    ))


def create_dpp(session: Session, dpp_id: str, product_id: str, manufacturer_id: str,
               batch_number: str, packaging_type: str) -> None:
    session.execute(text("""
        INSERT INTO dpps (dpp_id, product_id, manufacturer_id, batch_number, packaging_type)
        VALUES (CAST(:id AS uuid), :product, CAST(:manufacturer AS uuid), :batch, :packaging)
    """), {"id": dpp_id, "product": product_id, "manufacturer": manufacturer_id,
           "batch": batch_number, "packaging": packaging_type})


def add_credential(session: Session, dpp_id: str, version: int, issuer_did: str, jwt: str,
                   digest: str, document: dict, valid_from) -> None:
    session.execute(text("""
        INSERT INTO dpp_credentials (dpp_id, version, issuer_did, credential_jwt, credential_digest,
                                     document, valid_from)
        VALUES (CAST(:id AS uuid), :version, :issuer, :jwt, :digest, CAST(:document AS jsonb), :valid_from)
    """), {"id": dpp_id, "version": version, "issuer": issuer_did, "jwt": jwt, "digest": digest,
           "document": json.dumps(document), "valid_from": valid_from})


def supersede_current_credential(session: Session, dpp_id: str) -> None:
    session.execute(text("""
        UPDATE dpp_credentials SET superseded_at = now()
        WHERE dpp_id = CAST(:id AS uuid) AND superseded_at IS NULL
    """), {"id": dpp_id})


def set_current_version(session: Session, dpp_id: str, version: int, batch_number: str,
                        packaging_type: str) -> None:
    session.execute(text("""
        UPDATE dpps SET current_version = :version, batch_number = :batch,
                        packaging_type = :packaging, updated_at = now()
        WHERE dpp_id = CAST(:id AS uuid)
    """), {"id": dpp_id, "version": version, "batch": batch_number, "packaging": packaging_type})


def list_dpp_versions(session: Session, dpp_id: str) -> list:
    return list(session.execute(text("""
        SELECT version, credential_digest, valid_from, created_at, superseded_at, anchor_tx_hash
        FROM dpp_credentials WHERE dpp_id = CAST(:id AS uuid) ORDER BY version
    """), {"id": dpp_id}))


def get_credential_jwt(session: Session, dpp_id: str, version: int) -> str | None:
    return session.execute(text("""
        SELECT credential_jwt FROM dpp_credentials
        WHERE dpp_id = CAST(:id AS uuid) AND version = :version
    """), {"id": dpp_id, "version": version}).scalar_one_or_none()


def list_lifecycle_events(session: Session, dpp_id: str) -> list:
    """Historial del DPP en orden cronológico (eventTime; a igualdad, el orden en que se registró)."""
    return list(session.execute(text("""
        SELECT event_id::text AS event_id, dpp_id::text AS dpp_id, type::text AS type,
               actor_entity_id::text AS actor_entity_id, issuer_did,
               previous_status::text AS previous_status, new_status::text AS new_status,
               credential_jwt, credential_digest, epcis_event, recorded_at, tx_hash
        FROM lifecycle_events WHERE dpp_id = CAST(:id AS uuid)
        ORDER BY occurred_at, recorded_at, event_id
    """), {"id": dpp_id}))


def get_dpp_id_by_product(session: Session, product_id: str) -> str | None:
    return session.execute(text("SELECT dpp_id::text FROM dpps WHERE product_id = :product"),
                           {"product": product_id}).scalar_one_or_none()


# --- Reciclaje: sesiones, depósitos y evento de reciclaje -----------------------------------------

def release_expired_session(session: Session, citizen_id: str) -> None:
    """Una sesión caducada sin cerrar no debe impedir abrir otra (one_open_session_per_citizen)."""
    session.execute(text("""
        UPDATE recycling_sessions SET closed_at = expires_at
        WHERE citizen_id = CAST(:citizen AS uuid) AND closed_at IS NULL AND expires_at <= now()
    """), {"citizen": citizen_id})


def create_recycling_session(session: Session, citizen_id: str, point_id: str):
    return session.execute(text("""
        INSERT INTO recycling_sessions (citizen_id, point_id, expires_at)
        VALUES (CAST(:citizen AS uuid), CAST(:point AS uuid), now() + make_interval(secs => :ttl))
        RETURNING session_id::text AS session_id, point_id::text AS point_id, expires_at
    """), {"citizen": citizen_id, "point": point_id, "ttl": config.RECYCLING_SESSION_TTL}).one()


def get_open_session_id(session: Session, citizen_id: str) -> str | None:
    return session.execute(text("""
        SELECT session_id::text FROM recycling_sessions
        WHERE citizen_id = CAST(:citizen AS uuid) AND closed_at IS NULL
    """), {"citizen": citizen_id}).scalar_one_or_none()


def close_recycling_session(session: Session, session_id: str, citizen_id: str) -> bool:
    """False si la sesión no existe o es de otro. Cerrarla dos veces no cambia nada."""
    return session.execute(text("""
        UPDATE recycling_sessions SET closed_at = COALESCE(closed_at, now())
        WHERE session_id = CAST(:id AS uuid) AND citizen_id = CAST(:citizen AS uuid)
        RETURNING 1
    """), {"id": session_id, "citizen": citizen_id}).first() is not None


def get_open_sessions_at_point(session: Session, point_id: str) -> list:
    return list(session.execute(text("""
        SELECT session_id::text AS session_id, citizen_id::text AS citizen_id
        FROM recycling_sessions
        WHERE point_id = CAST(:point AS uuid) AND closed_at IS NULL AND expires_at > now()
    """), {"point": point_id}))


_DEPOSIT_SELECT = """
    SELECT deposit_id::text AS deposit_id, product_id,
           dpp_id::text AS dpp_id, citizen_id::text AS citizen_id, point_id::text AS point_id,
           result::text AS result, reasons, ml_type, ml_confidence, ml_model, image_ref,
           reward_status::text AS reward_status, reward_amount, reward_tx_hash, created_at
    FROM deposits
"""


def get_deposit(session: Session, deposit_id: str):
    return session.execute(text(f"{_DEPOSIT_SELECT} WHERE deposit_id = CAST(:id AS uuid)"),
                           {"id": deposit_id}).first()


def get_deposit_by_key(session: Session, idempotency_key: str):
    return session.execute(text(f"{_DEPOSIT_SELECT} WHERE idempotency_key = CAST(:key AS uuid)"),
                           {"key": idempotency_key}).first()


def list_citizen_deposits(session: Session, citizen_id: str, limit: int,
                          after: tuple[str, str] | None = None) -> list:
    """Más recientes primero. `after` = (created_at, deposit_id) del último de la página anterior."""
    params = {"citizen": citizen_id, "limit": limit}
    keyset = ""
    if after is not None:
        keyset = "AND (created_at, deposit_id) < (CAST(:after_ts AS timestamptz), CAST(:after_id AS uuid))"
        params["after_ts"], params["after_id"] = after
    return list(session.execute(text(f"""
        {_DEPOSIT_SELECT} WHERE citizen_id = CAST(:citizen AS uuid) {keyset}
        ORDER BY created_at DESC, deposit_id DESC LIMIT :limit
    """), params))


def create_deposit(session: Session, idempotency_key: str, session_id: str, product_id: str,
                   dpp_id: str | None, citizen_id: str, point_id: str, result: str,
                   reasons: list[str], ml_type: str, ml_confidence, ml_model: str,
                   image_ref: str | None, reward_status: str | None,
                   reward_amount: int | None) -> str:
    return session.execute(text("""
        INSERT INTO deposits (idempotency_key, session_id, product_id, dpp_id, citizen_id, point_id,
                              result, reasons, ml_type, ml_confidence, ml_model, image_ref,
                              reward_status, reward_amount)
        VALUES (CAST(:key AS uuid), CAST(:session AS uuid), :product, CAST(:dpp AS uuid),
                CAST(:citizen AS uuid), CAST(:point AS uuid), CAST(:result AS deposit_result),
                CAST(:reasons AS text[]), :ml_type, :ml_confidence, :ml_model, :image_ref,
                CAST(:reward_status AS reward_status), :reward_amount)
        RETURNING deposit_id::text
    """), {"key": idempotency_key, "session": session_id, "product": product_id, "dpp": dpp_id,
           "citizen": citizen_id, "point": point_id, "result": result, "reasons": reasons,
           "ml_type": ml_type, "ml_confidence": ml_confidence, "ml_model": ml_model,
           "image_ref": image_ref, "reward_status": reward_status,
           "reward_amount": reward_amount}).scalar_one()


def record_lifecycle_event(session: Session, event_id: str, dpp_id: str, event_type: str, actor_id: str,
                           issuer_did: str, previous_status: str, new_status: str, jwt: str, digest: str,
                           epcis_event: dict, occurred_at, read_point: str) -> None:
    """Evento del ciclo de vida (append-only) y nuevo estado del DPP. El llamante tiene el DPP bloqueado."""
    session.execute(text("""
        INSERT INTO lifecycle_events (event_id, dpp_id, type, actor_entity_id, issuer_did, previous_status,
                                      new_status, credential_jwt, credential_digest, epcis_event,
                                      occurred_at, read_point)
        VALUES (CAST(:event AS uuid), CAST(:dpp AS uuid), CAST(:type AS lifecycle_event), CAST(:actor AS uuid),
                :issuer, CAST(:previous AS lifecycle_status), CAST(:new AS lifecycle_status), :jwt, :digest,
                CAST(:epcis AS jsonb), :occurred_at, :read_point)
    """), {"event": event_id, "dpp": dpp_id, "type": event_type, "actor": actor_id, "issuer": issuer_did,
           "previous": previous_status, "new": new_status, "jwt": jwt, "digest": digest,
           "epcis": json.dumps(epcis_event), "occurred_at": occurred_at, "read_point": read_point})
    session.execute(text("""
        UPDATE dpps SET status = CAST(:status AS lifecycle_status), updated_at = now()
        WHERE dpp_id = CAST(:id AS uuid)
    """), {"id": dpp_id, "status": new_status})


def record_recycling(session: Session, event_id: str, dpp_id: str, point_id: str, issuer_did: str,
                     previous_status: str, jwt: str, digest: str, epcis_event: dict, occurred_at,
                     read_point: str) -> None:
    """Evento RECYCLED y estado del DPP. El llamante tiene el DPP bloqueado."""
    record_lifecycle_event(session, event_id, dpp_id, "RECYCLED", point_id, issuer_did, previous_status,
                           "RECYCLED", jwt, digest, epcis_event, occurred_at, read_point)


def last_event_time(session: Session, dpp_id: str):
    """eventTime del último evento del DPP (None si no tiene)."""
    return session.execute(text("SELECT max(occurred_at) FROM lifecycle_events WHERE dpp_id = CAST(:id AS uuid)"),
                           {"id": dpp_id}).scalar_one()



# --- Cola de la blockchain (chain_jobs; la procesa app/blockchain.py) ----------------------------
# Se llaman dentro de la transacción del dato: el trabajo existe si y solo si el dato existe.

_NEXT_STEP = """(SELECT count(*) FROM dpp_credentials WHERE dpp_id = CAST(:dpp AS uuid))
               + (SELECT count(*) FROM lifecycle_events WHERE dpp_id = CAST(:dpp AS uuid))"""


def enqueue_entity_job(session: Session, kind: str, entity_id: str) -> None:
    """REGISTER_ENTITY (alta o reactivación) o DEACTIVATE_ENTITY (baja)."""
    session.execute(text("INSERT INTO chain_jobs (kind, entity_id) VALUES (CAST(:kind AS chain_job_kind), "
                         "CAST(:id AS uuid))"), {"kind": kind, "id": entity_id})


def enqueue_anchor_credential(session: Session, dpp_id: str, version: int) -> None:
    """Anclar una versión del DPP, ya insertada. Su etapa es el número de credenciales y eventos del
    envase (append-only): 1 para el DPP nuevo, y así sucesivamente. El DPP está bloqueado o es nuevo."""
    session.execute(text(f"""
        INSERT INTO chain_jobs (kind, dpp_id, credential_version, step, step_type)
        VALUES ('ANCHOR', CAST(:dpp AS uuid), :version, {_NEXT_STEP}, :type)
    """), {"dpp": dpp_id, "version": version, "type": "DPP_ISSUED" if version == 1 else "DPP_VERSION"})


def enqueue_anchor_event(session: Session, dpp_id: str, event_id: str, event_type: str) -> None:
    """Anclar un evento (DTE), ya insertado. stepType = tipo del evento (SHIPPED... RECYCLED)."""
    session.execute(text(f"""
        INSERT INTO chain_jobs (kind, dpp_id, event_id, step, step_type)
        VALUES ('ANCHOR', CAST(:dpp AS uuid), CAST(:event AS uuid), {_NEXT_STEP}, :type)
    """), {"dpp": dpp_id, "event": event_id, "type": event_type})


def enqueue_record_recycling(session: Session, dpp_id: str, deposit_id: str) -> None:
    """recordRecycling del depósito aceptado: los ECO a la wallet del ciudadano."""
    session.execute(text("INSERT INTO chain_jobs (kind, dpp_id, deposit_id) VALUES "
                         "('RECORD_RECYCLING', CAST(:dpp AS uuid), CAST(:deposit AS uuid))"),
                    {"dpp": dpp_id, "deposit": deposit_id})
