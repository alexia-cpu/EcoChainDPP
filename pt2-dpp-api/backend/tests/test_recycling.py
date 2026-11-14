"""Reciclaje: sesiones, depósitos y validación cruzada. Un test por cada regla de createDeposit."""
from __future__ import annotations

import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import text

from app import config
from app.routers.recycling import PACKAGING_TO_MATERIAL
from app.schemas import MLClassification
from app.security.credentials import DPP_SCHEMA, dpp_vc, platform_did_document
from app.security.tokens import create_access_token
from test_entities_dpp import DEMO_DID, DEMO_ID, DEMO_KEY, insert_entity, new_vc, post_dpp, sign

POINT_ID = "22222222-3333-4444-8555-666666666666"
OTHER_POINT_ID = "33333333-4444-4555-8666-777777777777"
NOT_A_POINT_ID = "44444444-5555-4666-8777-888888888888"


def bearer(user_id, roles, entity_id=None):
    return {"Authorization": f"Bearer {create_access_token(user_id, list(roles), entity_id)}"}


MANUFACTURER = bearer(str(uuid4()), ["MANUFACTURER"], DEMO_ID)
POINT = bearer(str(uuid4()), ["RECYCLING_POINT"], POINT_ID)
OTHER_POINT = bearer(str(uuid4()), ["RECYCLING_POINT"], OTHER_POINT_ID)
ADMIN = bearer(str(uuid4()), ["ADMIN"])


def new_key():
    return ec.generate_private_key(ec.SECP256K1()).public_key()


def insert_citizen(db) -> dict:
    with db.begin() as conn:
        user_id = conn.execute(text("""
            INSERT INTO users (email, password_hash, display_name, account_type)
            VALUES (:email, 'x', 'Ciudadana', 'CITIZEN') RETURNING user_id::text
        """), {"email": f"{uuid4()}@example.com"}).scalar_one()
    return {"id": user_id, "headers": bearer(user_id, ["CITIZEN"])}


@pytest.fixture
def world(db):
    insert_entity(db, DEMO_ID, DEMO_KEY.public_key())
    insert_entity(db, POINT_ID, new_key(), roles="{RECYCLING_POINT}")
    insert_entity(db, OTHER_POINT_ID, new_key(), roles="{RECYCLING_POINT}")
    insert_entity(db, NOT_A_POINT_ID, new_key(), roles="{LOGISTICS}")
    return db


@pytest.fixture
def citizen(world):
    return insert_citizen(world)


def new_dpp(client, packaging="PET_BOTTLE_CLEAR", recyclable=True) -> str:
    vc = new_vc()
    vc["credentialSubject"]["characteristics"].update(packagingType=packaging, recyclable=recyclable)
    r = post_dpp(client, sign(vc), MANUFACTURER)
    assert r.status_code == 201, r.text
    return r.json()["productId"]


def open_session(client, citizen, point_id=POINT_ID) -> str:
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": point_id})
    assert r.status_code == 201, r.text
    return r.json()["sessionId"]


def deposit_body(product_id, category="plastic", confidence=0.93, **extra):
    return {"productId": product_id,
            "classification": {"materialCategory": category, "confidence": confidence, "modelVersion": "v1"},
            **extra}


def post_deposit(client, body, headers=POINT, key=None):
    return client.post("/v1/recycling/deposits", json=body,
                       headers={**headers, "Idempotency-Key": key or str(uuid4())})


def dpp_status(client, product_id) -> str:
    return client.get(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}").json()["status"]


def assert_rejected_with(response, *reasons):
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["result"] == "REJECTED"
    assert body["reasons"] == list(reasons)
    assert body["reward"] is None
    return body


def count(db, table) -> int:
    with db.connect() as conn:
        return conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


# --- Sesiones -------------------------------------------------------------------------------------

def test_open_session(client, citizen):
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": POINT_ID})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["pointId"] == POINT_ID and body["sessionId"] and body["expiresAt"]


def test_session_lasts_the_configured_time(client, citizen, world):
    session_id = open_session(client, citizen)
    with world.connect() as conn:
        seconds = conn.execute(text("""
            SELECT extract(epoch FROM expires_at - created_at) FROM recycling_sessions
            WHERE session_id = CAST(:id AS uuid)
        """), {"id": session_id}).scalar_one()
    assert abs(float(seconds) - config.RECYCLING_SESSION_TTL) < 5


@pytest.mark.parametrize("headers", [POINT, MANUFACTURER, ADMIN])
def test_only_citizens_open_sessions(client, world, headers):
    r = client.post("/v1/recycling/sessions", headers=headers, json={"pointId": POINT_ID})
    assert r.status_code == 403


def test_session_requires_token(client, world):
    assert client.post("/v1/recycling/sessions", json={"pointId": POINT_ID}).status_code == 401


@pytest.mark.parametrize("point_id", [str(uuid4()), NOT_A_POINT_ID])
def test_session_at_something_that_is_not_a_point(client, citizen, point_id):
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": point_id})
    assert r.status_code == 404


def test_session_at_inactive_point(client, citizen, world):
    with world.begin() as conn:
        conn.execute(text("UPDATE entities SET active = FALSE WHERE entity_id = CAST(:id AS uuid)"), {"id": POINT_ID})
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": POINT_ID})
    assert r.status_code == 404


def test_session_rejects_extra_fields(client, citizen):
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"],
                    json={"pointId": POINT_ID, "citizenId": str(uuid4())})
    assert r.status_code == 422


def test_second_open_session_conflicts_and_says_which(client, citizen):
    session_id = open_session(client, citizen)
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": OTHER_POINT_ID})
    assert r.status_code == 409
    assert r.json()["sessionId"] == session_id


def expire(db, session_id):
    with db.begin() as conn:
        conn.execute(text("""
            UPDATE recycling_sessions SET expires_at = now() - interval '1 second', created_at = now() - interval '1 hour'
            WHERE session_id = CAST(:id AS uuid)
        """), {"id": session_id})


def test_expired_session_does_not_block_a_new_one(client, citizen, world):
    expire(world, open_session(client, citizen))
    open_session(client, citizen)


def test_close_session_then_open_another(client, citizen):
    session_id = open_session(client, citizen)
    assert client.delete(f"/v1/recycling/sessions/{session_id}", headers=citizen["headers"]).status_code == 204
    assert client.delete(f"/v1/recycling/sessions/{session_id}", headers=citizen["headers"]).status_code == 204
    open_session(client, citizen)


def test_cannot_close_someone_elses_session(client, citizen, world):
    session_id = open_session(client, citizen)
    other = insert_citizen(world)
    assert client.delete(f"/v1/recycling/sessions/{session_id}", headers=other["headers"]).status_code == 404
    r = client.post("/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": POINT_ID})
    assert r.status_code == 409  # sigue abierta


# --- Depósito aceptado ----------------------------------------------------------------------------

def test_accepted_deposit_end_to_end(client, citizen, world):
    product_id = new_dpp(client)
    open_session(client, citizen)

    r = post_deposit(client, deposit_body(product_id))

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["result"] == "ACCEPTED" and body["reasons"] == []
    assert body["productId"] == product_id and body["dppId"] == product_id.rsplit("/", 1)[1]
    assert body["citizenId"] == citizen["id"] and body["pointId"] == POINT_ID
    assert body["classification"] == {"materialCategory": "plastic", "confidence": 0.93, "modelVersion": "v1"}
    assert body["reward"] == {"status": "PENDING", "amount": "5", "txHash": None}  # plástico
    assert dpp_status(client, product_id) == "RECYCLED"


def test_recycling_event_is_a_valid_dte_signed_by_the_platform(client, citizen, world):
    product_id = new_dpp(client)
    open_session(client, citizen)
    post_deposit(client, deposit_body(product_id))

    with world.connect() as conn:
        event = conn.execute(text("SELECT * FROM lifecycle_events")).one()
    dte_schema = json.loads(dpp_vc.DTE_SCHEMA.read_text(encoding="utf-8"))
    checks, vc, errors = dpp_vc.verify_dte_jwt(event.credential_jwt, lambda _did: platform_did_document(),
                                               dte_schema, dpp_vc.PLATFORM_DID)
    assert checks.valid, errors
    assert event.credential_digest == dpp_vc.credential_digest(event.credential_jwt)
    assert (event.type, event.previous_status, event.new_status) == ("RECYCLED", "MANUFACTURED", "RECYCLED")
    assert str(event.actor_entity_id) == POINT_ID
    assert event.issuer_did == dpp_vc.PLATFORM_DID
    subject = vc["credentialSubject"][0]
    assert subject["epcList"] == [product_id]
    assert (subject["action"], subject["bizStep"], subject["disposition"]) == ("DELETE", "collecting", "recycled")
    assert subject["eventID"] == f"urn:uuid:{event.event_id}"
    assert vc["id"].endswith(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}/events/{event.event_id}")
    assert event.read_point == dpp_vc.did_for_entity(POINT_ID)


def test_every_category_of_the_translation_table_is_accepted(client, citizen):
    open_session(client, citizen)
    for packaging, category in PACKAGING_TO_MATERIAL.items():
        r = post_deposit(client, deposit_body(new_dpp(client, packaging), category))
        assert r.json()["result"] == "ACCEPTED", packaging
        assert r.json()["reward"]["amount"] == str(config.REWARD_BY_MATERIAL[category]), packaging


def test_reward_depends_on_the_material():
    assert config.REWARD_BY_MATERIAL == {"battery": 20, "clothes": 15, "metal": 10, "glass": 10,
                                         "plastic": 5, "cardboard": 3}


def test_every_ml_category_has_a_reward():
    # Si PT1 añade una clase, hay que darle recompensa (si no, aceptar ese depósito fallaría)
    categories = MLClassification.model_json_schema()["properties"]["materialCategory"]["enum"]
    assert set(categories) == set(config.REWARD_BY_MATERIAL) == set(PACKAGING_TO_MATERIAL.values())


def test_rejected_deposit_has_no_reward(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client, "BATTERY"), "plastic"))
    assert r.json()["result"] == "REJECTED" and r.json()["reward"] is None


def test_translation_table_covers_the_dpp_schema():
    assert set(DPP_SCHEMA["$defs"]["PackagingType"]["enum"]) == {*PACKAGING_TO_MATERIAL, "OTHER"}


def test_confidence_exactly_at_the_threshold_is_accepted(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client),
                                          confidence=config.ML_CONFIDENCE_THRESHOLD))
    assert r.json()["result"] == "ACCEPTED"


def test_without_platform_key_nothing_is_recorded(client, citizen, world, monkeypatch):
    product_id = new_dpp(client)
    open_session(client, citizen)
    monkeypatch.setattr(config, "PLATFORM_PRIVATE_JWK", "")
    key = str(uuid4())

    r = post_deposit(client, deposit_body(product_id), key=key)

    assert r.status_code == 503
    assert count(world, "deposits") == 0 and count(world, "lifecycle_events") == 0
    assert dpp_status(client, product_id) == "MANUFACTURED"
    monkeypatch.undo()  # con la clave de vuelta, el reintento funciona
    assert post_deposit(client, deposit_body(product_id), key=key).json()["result"] == "ACCEPTED"


# --- De qué ciudadano es el envase: la sesión abierta en el punto ---------------------------------

def assert_no_citizen(response, code, world):
    assert response.status_code == 409, response.text
    assert response.json()["code"] == code
    assert count(world, "deposits") == 0 and count(world, "lifecycle_events") == 0


def test_no_session_at_the_point(client, world):
    r = post_deposit(client, deposit_body(new_dpp(client)))
    assert_no_citizen(r, "NO_OPEN_SESSION", world)


def test_closed_session_does_not_count(client, citizen, world):
    session_id = open_session(client, citizen)
    client.delete(f"/v1/recycling/sessions/{session_id}", headers=citizen["headers"])
    assert_no_citizen(post_deposit(client, deposit_body(new_dpp(client))), "NO_OPEN_SESSION", world)


def test_expired_session_does_not_count(client, citizen, world):
    expire(world, open_session(client, citizen))
    assert_no_citizen(post_deposit(client, deposit_body(new_dpp(client))), "NO_OPEN_SESSION", world)


def test_session_at_another_point_does_not_count(client, citizen, world):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client)), OTHER_POINT)
    assert_no_citizen(r, "NO_OPEN_SESSION", world)


def test_two_sessions_at_the_point_are_never_guessed(client, citizen, world):
    open_session(client, citizen)
    open_session(client, insert_citizen(world))
    product_id = new_dpp(client)
    assert_no_citizen(post_deposit(client, deposit_body(product_id)), "MULTIPLE_OPEN_SESSIONS", world)
    assert dpp_status(client, product_id) == "MANUFACTURED"


def test_when_one_of_two_closes_the_deposit_goes_to_the_other(client, citizen, world):
    first = open_session(client, citizen)
    other = insert_citizen(world)
    open_session(client, other)
    client.delete(f"/v1/recycling/sessions/{first}", headers=citizen["headers"])
    assert post_deposit(client, deposit_body(new_dpp(client))).json()["citizenId"] == other["id"]


def test_expired_session_does_not_make_it_ambiguous(client, citizen, world):
    expire(world, open_session(client, citizen))
    other = insert_citizen(world)
    open_session(client, other)
    assert post_deposit(client, deposit_body(new_dpp(client))).json()["citizenId"] == other["id"]


def test_each_point_credits_its_own_citizen(client, citizen, world):
    other = insert_citizen(world)
    open_session(client, citizen)
    open_session(client, other, OTHER_POINT_ID)
    assert post_deposit(client, deposit_body(new_dpp(client))).json()["citizenId"] == citizen["id"]
    assert post_deposit(client, deposit_body(new_dpp(client)), OTHER_POINT).json()["citizenId"] == other["id"]


def test_deposit_is_linked_to_the_session(client, citizen, world):
    session_id = open_session(client, citizen)
    post_deposit(client, deposit_body(new_dpp(client)))
    with world.connect() as conn:
        assert str(conn.execute(text("SELECT session_id FROM deposits")).scalar_one()) == session_id


def test_retry_after_closing_the_session_returns_the_same_deposit(client, citizen, world):
    session_id = open_session(client, citizen)
    body = deposit_body(new_dpp(client))
    key = str(uuid4())
    first = post_deposit(client, body, key=key)
    client.delete(f"/v1/recycling/sessions/{session_id}", headers=citizen["headers"])
    assert post_deposit(client, body, key=key).json() == first.json()


def test_all_reasons_are_reported_together(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client, recyclable=False), "metal", 0.1))
    assert_rejected_with(r, "TYPE_MISMATCH", "LOW_CONFIDENCE", "NOT_RECYCLABLE")


# --- Rechazos: cada regla -------------------------------------------------------------------------

def test_unknown_product(client, citizen, world):
    open_session(client, citizen)
    body = assert_rejected_with(
        post_deposit(client, deposit_body("https://example.com/otra-cosa")),
        "DPP_NOT_FOUND")
    assert body["dppId"] is None and body["productId"] == "https://example.com/otra-cosa"
    assert count(world, "deposits") == 1  # el rechazo queda para auditoría


def test_product_id_is_not_normalised(client, citizen):
    product_id = new_dpp(client)
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(product_id + "/"))
    assert_rejected_with(r, "DPP_NOT_FOUND")


def _break_signature(jwt: str) -> str:
    head, payload, signature = jwt.split(".")
    raw = bytearray(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)))
    raw[0] ^= 1
    return f"{head}.{payload}.{dpp_vc.b64u(bytes(raw))}"


def test_credential_that_no_longer_verifies(client, citizen, world):
    """Una fila de la BD manipulada: la firma se comprueba en cada depósito, no solo al registrar."""
    dpp_id = str(uuid4())
    vc = new_vc(dpp_id=dpp_id)
    product_id = vc["credentialSubject"]["id"]
    with world.begin() as conn:
        conn.execute(text("""
            INSERT INTO dpps (dpp_id, product_id, manufacturer_id, batch_number, packaging_type)
            VALUES (CAST(:id AS uuid), :product, CAST(:maker AS uuid), 'L1', 'PET_BOTTLE_CLEAR')
        """), {"id": dpp_id, "product": product_id, "maker": DEMO_ID})
        jwt = _break_signature(sign(vc))
        conn.execute(text("""
            INSERT INTO dpp_credentials (dpp_id, version, issuer_did, credential_jwt, credential_digest,
                                         document, valid_from)
            VALUES (CAST(:id AS uuid), 1, :did, :jwt, :digest, CAST(:doc AS jsonb), now())
        """), {"id": dpp_id, "did": DEMO_DID, "jwt": jwt, "digest": dpp_vc.credential_digest(jwt),
               "doc": json.dumps(vc)})
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(product_id))
    assert_rejected_with(r, "CREDENTIAL_INVALID")


def test_inactive_manufacturer(client, citizen, world):
    product_id = new_dpp(client)
    with world.begin() as conn:
        conn.execute(text("UPDATE entities SET active = FALSE WHERE entity_id = CAST(:id AS uuid)"), {"id": DEMO_ID})
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(product_id))
    assert_rejected_with(r, "MANUFACTURER_INACTIVE")


def test_already_recycled(client, citizen):
    product_id = new_dpp(client)
    open_session(client, citizen)
    assert post_deposit(client, deposit_body(product_id)).json()["result"] == "ACCEPTED"
    assert_rejected_with(post_deposit(client, deposit_body(product_id)), "ALREADY_RECYCLED")


def test_material_does_not_match(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client), "metal"))
    assert_rejected_with(r, "TYPE_MISMATCH")


@pytest.mark.parametrize("category", ["plastic", "glass", "cardboard", "metal", "battery", "clothes"])
def test_packaging_other_never_matches(client, citizen, category):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client, "OTHER"), category))
    assert_rejected_with(r, "TYPE_MISMATCH")


def test_low_confidence(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client), confidence=0.7999))
    assert_rejected_with(r, "LOW_CONFIDENCE")


def test_threshold_is_configurable(client, citizen, monkeypatch):
    monkeypatch.setattr(config, "ML_CONFIDENCE_THRESHOLD", 0.95)
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client), confidence=0.93))
    assert_rejected_with(r, "LOW_CONFIDENCE")


def test_not_recyclable(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client, recyclable=False)))
    assert_rejected_with(r, "NOT_RECYCLABLE")


def test_rejection_changes_nothing(client, citizen, world):
    product_id = new_dpp(client)
    open_session(client, citizen)
    post_deposit(client, deposit_body(product_id, "metal"))
    assert dpp_status(client, product_id) == "MANUFACTURED"
    assert count(world, "lifecycle_events") == 0


# --- Quién puede depositar ------------------------------------------------------------------------

def test_deposit_requires_token(client, world):
    r = client.post("/v1/recycling/deposits", json=deposit_body("https://e.com/a"),
                    headers={"Idempotency-Key": str(uuid4())})
    assert r.status_code == 401


def test_citizen_cannot_deposit(client, citizen):
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(new_dpp(client)), citizen["headers"])
    assert r.status_code == 403


def test_role_is_checked_in_the_database_not_only_in_the_token(client, citizen, world):
    """El token dice RECYCLING_POINT, pero la entidad ya no tiene ese rol."""
    open_session(client, citizen)
    stale = bearer(str(uuid4()), ["RECYCLING_POINT"], NOT_A_POINT_ID)
    assert post_deposit(client, deposit_body(new_dpp(client)), stale).status_code == 403


def test_deactivated_point_cannot_deposit(client, citizen, world):
    open_session(client, citizen)
    product_id = new_dpp(client)
    with world.begin() as conn:
        conn.execute(text("UPDATE entities SET active = FALSE WHERE entity_id = CAST(:id AS uuid)"), {"id": POINT_ID})
    assert post_deposit(client, deposit_body(product_id)).status_code == 403


# --- Validación de la entrada ---------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    {"classification": {"materialCategory": "wood", "confidence": 0.9, "modelVersion": "v1"}},
    {"classification": {"materialCategory": "plastic", "confidence": 1.01, "modelVersion": "v1"}},
    {"classification": {"materialCategory": "plastic", "confidence": -0.1, "modelVersion": "v1"}},
    {"classification": {"materialCategory": "plastic", "confidence": 0.9, "modelVersion": "x" * 51}},
    {"classification": {"materialCategory": "plastic", "confidence": 0.9, "modelVersion": "a\x00b"}},
    {"classification": {"materialCategory": "plastic", "confidence": 0.9}},
    {"classification": {"materialCategory": "plastic", "confidence": 0.9, "modelVersion": "v1", "x": 1}},
    {"productId": "esto no es una uri"},
    {"productId": "https://e.com/\x00"},
    {"productId": "https://e.com/" + "a" * 300},
    {"imageRef": "x" * 301},
    {"citizenId": str(uuid4())},
    {"sessionId": str(uuid4())},  # el punto ya no lo envía
])
def test_invalid_input(client, citizen, world, change):
    body = deposit_body("https://e.com/a") | change
    r = post_deposit(client, body)
    assert r.status_code == 422, r.text
    assert count(world, "deposits") == 0


def test_nan_confidence_is_rejected(client, world):
    raw = json.dumps(deposit_body("https://e.com/a")).replace("0.93", "NaN")
    r = client.post("/v1/recycling/deposits", content=raw,
                    headers={**POINT, "Content-Type": "application/json", "Idempotency-Key": str(uuid4())})
    assert r.status_code == 422


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "no-es-un-uuid"}])
def test_idempotency_key_is_required_and_must_be_a_uuid(client, world, headers):
    r = client.post("/v1/recycling/deposits", json=deposit_body("https://e.com/a"),
                    headers={**POINT, **headers})
    assert r.status_code == 422


# --- Idempotencia y concurrencia ------------------------------------------------------------------

def test_retry_returns_the_same_deposit(client, citizen, world):
    open_session(client, citizen)
    body = deposit_body(new_dpp(client))
    key = str(uuid4())
    first = post_deposit(client, body, key=key)
    second = post_deposit(client, body, key=key)
    assert second.status_code == 201 and second.json() == first.json()
    assert second.json()["result"] == "ACCEPTED"  # no ALREADY_RECYCLED
    assert count(world, "deposits") == 1 and count(world, "lifecycle_events") == 1


def test_retry_of_a_rejection_returns_the_same_rejection(client, citizen, world):
    open_session(client, citizen)
    body = deposit_body(new_dpp(client), "metal")
    key = str(uuid4())
    assert post_deposit(client, body, key=key).json() == post_deposit(client, body, key=key).json()
    assert count(world, "deposits") == 1


def test_retry_still_works_after_the_session_expires(client, citizen, world):
    session_id = open_session(client, citizen)
    body = deposit_body(new_dpp(client))
    key = str(uuid4())
    first = post_deposit(client, body, key=key)
    expire(world, session_id)
    assert post_deposit(client, body, key=key).json() == first.json()


def test_same_key_with_other_data_is_an_error(client, citizen, world):
    open_session(client, citizen)
    product_id = new_dpp(client)
    key = str(uuid4())
    post_deposit(client, deposit_body(product_id), key=key)
    r = post_deposit(client, deposit_body(product_id, confidence=0.99), key=key)
    assert r.status_code == 422
    assert count(world, "deposits") == 1


def test_retry_with_a_confidence_that_needs_rounding(client, citizen):
    open_session(client, citizen)
    body = deposit_body(new_dpp(client), confidence=0.93456789)
    key = str(uuid4())
    assert post_deposit(client, body, key=key).status_code == 201
    assert post_deposit(client, body, key=key).status_code == 201


def test_another_points_key_does_not_reveal_its_deposit(client, citizen):
    open_session(client, citizen)
    body = deposit_body(new_dpp(client))
    key = str(uuid4())
    post_deposit(client, body, key=key)
    r = post_deposit(client, body, OTHER_POINT, key=key)
    assert r.status_code == 422
    assert "depositId" not in r.json()


def overlapping(db, client, product_id, send, times=4):
    """Lanza `times` peticiones que se solapan de verdad: el test retiene la fila del DPP hasta que
    todas han llegado a ella. Sin esto, las peticiones son tan rápidas que casi nunca coinciden."""
    with db.connect() as conn, ThreadPoolExecutor(times) as pool:
        conn.execute(text("SELECT 1 FROM dpps WHERE product_id = :p FOR UPDATE"), {"p": product_id})
        futures = [pool.submit(send) for _ in range(times)]
        time.sleep(0.5)
        conn.rollback()  # suelta el bloqueo
        return [future.result() for future in futures]


def test_simultaneous_deposits_of_the_same_package_only_one_wins(client, citizen, world):
    product_id = new_dpp(client)
    open_session(client, citizen)
    responses = overlapping(world, client, product_id,
                            lambda: post_deposit(client, deposit_body(product_id)))
    assert [r.status_code for r in responses] == [201] * 4
    assert sorted(r.json()["result"] for r in responses) == ["ACCEPTED"] + ["REJECTED"] * 3
    assert all(r.json()["reasons"] == ["ALREADY_RECYCLED"] for r in responses if r.json()["result"] == "REJECTED")
    assert count(world, "lifecycle_events") == 1


def test_simultaneous_retries_with_the_same_key_return_one_deposit(client, citizen, world):
    product_id = new_dpp(client)
    open_session(client, citizen)
    body = deposit_body(product_id)
    key = str(uuid4())
    responses = overlapping(world, client, product_id, lambda: post_deposit(client, body, key=key))
    assert [r.status_code for r in responses] == [201] * 4
    assert len({r.json()["depositId"] for r in responses}) == 1
    assert {r.json()["result"] for r in responses} == {"ACCEPTED"}
    assert count(world, "deposits") == 1 and count(world, "lifecycle_events") == 1


def test_simultaneous_sessions_only_one_opens(client, citizen, world):
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: client.post(
            "/v1/recycling/sessions", headers=citizen["headers"], json={"pointId": POINT_ID}), range(8)))
    assert sorted(r.status_code for r in responses) == [201] + [409] * 7


# --- Consultas ------------------------------------------------------------------------------------

@pytest.fixture
def deposit(client, citizen):
    open_session(client, citizen)
    return post_deposit(client, deposit_body(new_dpp(client))).json()


def test_owner_point_and_admin_can_read_a_deposit(client, citizen, deposit):
    for headers in (citizen["headers"], POINT, ADMIN):
        r = client.get(f"/v1/recycling/deposits/{deposit['depositId']}", headers=headers)
        assert r.status_code == 200 and r.json() == deposit


def test_others_get_404_when_reading_a_deposit(client, world, deposit):
    other = insert_citizen(world)
    for headers in (other["headers"], OTHER_POINT, MANUFACTURER):
        r = client.get(f"/v1/recycling/deposits/{deposit['depositId']}", headers=headers)
        assert r.status_code == 404


def test_reading_a_deposit_requires_token(client, deposit):
    assert client.get(f"/v1/recycling/deposits/{deposit['depositId']}").status_code == 401


def test_unknown_deposit(client, world):
    assert client.get(f"/v1/recycling/deposits/{uuid4()}", headers=ADMIN).status_code == 404


def test_my_deposits_only_shows_mine_and_paginates(client, citizen, world):
    open_session(client, citizen)
    mine = [post_deposit(client, deposit_body(new_dpp(client))).json()["depositId"] for _ in range(3)]
    other = insert_citizen(world)
    open_session(client, other, OTHER_POINT_ID)
    post_deposit(client, deposit_body(new_dpp(client)), OTHER_POINT)

    first = client.get("/v1/users/me/deposits?limit=2", headers=citizen["headers"]).json()
    second = client.get(f"/v1/users/me/deposits?limit=2&cursor={first['nextCursor']}", headers=citizen["headers"]).json()

    assert [d["depositId"] for d in first["items"] + second["items"]] == list(reversed(mine))
    assert second["nextCursor"] is None


def test_my_deposits_includes_rejections(client, citizen):
    open_session(client, citizen)
    post_deposit(client, deposit_body(new_dpp(client), "metal"))
    items = client.get("/v1/users/me/deposits", headers=citizen["headers"]).json()["items"]
    assert [d["result"] for d in items] == ["REJECTED"]


def test_my_deposits_is_only_for_citizens(client, world):
    assert client.get("/v1/users/me/deposits", headers=POINT).status_code == 403
    assert client.get("/v1/users/me/deposits").status_code == 401


def test_my_deposits_bad_cursor(client, citizen):
    r = client.get("/v1/users/me/deposits?cursor=basura", headers=citizen["headers"])
    assert r.status_code == 422
