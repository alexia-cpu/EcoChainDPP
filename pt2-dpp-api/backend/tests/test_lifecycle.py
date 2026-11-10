"""GET /dpp/{id}/events: historial público del ciclo de vida (de momento, el evento de reciclaje)."""
from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy import text

from app.security.credentials import dpp_vc, platform_did_document
from test_recycling import (POINT_ID, citizen, deposit_body, new_dpp, open_session,  # noqa: F401
                            post_deposit, world)


def events_of(client, product_id):
    return client.get(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}/events")


def recycle(client, citizen) -> str:  # noqa: F811
    product_id = new_dpp(client)
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(product_id))
    assert r.json()["result"] == "ACCEPTED", r.text
    return product_id


def test_unknown_dpp_is_404(client, world):  # noqa: F811
    r = client.get(f"/v1/dpp/{uuid4()}/events")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


def test_invalid_id_is_422(client, world):  # noqa: F811
    assert client.get("/v1/dpp/no-es-un-uuid/events").status_code == 422


def test_new_dpp_has_no_events(client, world):  # noqa: F811
    r = events_of(client, new_dpp(client))
    assert r.status_code == 200 and r.json() == []


def test_rejected_deposit_creates_no_event(client, citizen, world):  # noqa: F811
    product_id = new_dpp(client)
    open_session(client, citizen)
    assert post_deposit(client, deposit_body(product_id, "glass")).json()["result"] == "REJECTED"
    assert events_of(client, product_id).json() == []


def test_recycling_event_is_listed_without_authentication(client, citizen, world):  # noqa: F811
    product_id = recycle(client, citizen)

    r = events_of(client, product_id)  # sin cabecera Authorization: lectura pública

    assert r.status_code == 200, r.text
    [event] = r.json()
    with world.connect() as conn:
        row = conn.execute(text("SELECT * FROM lifecycle_events")).one()
    assert event == {
        "eventId": str(row.event_id),
        "dppId": product_id.rsplit("/", 1)[1],
        "type": "RECYCLED",
        "actorEntityId": POINT_ID,
        "issuerDid": dpp_vc.PLATFORM_DID,
        "previousStatus": "MANUFACTURED",
        "newStatus": "RECYCLED",
        "credential": row.credential_jwt,
        "credentialDigest": row.credential_digest,
        "epcisEvent": row.epcis_event,
        "recordedAt": event["recordedAt"],
        "txHash": None,
    }


def test_listed_credential_verifies_and_matches_the_decoded_event(client, citizen, world):  # noqa: F811
    product_id = recycle(client, citizen)
    [event] = events_of(client, product_id).json()

    dte_schema = json.loads(dpp_vc.DTE_SCHEMA.read_text(encoding="utf-8"))
    checks, vc, errors = dpp_vc.verify_dte_jwt(event["credential"], lambda _did: platform_did_document(),
                                               dte_schema, dpp_vc.PLATFORM_DID)
    assert checks.valid, errors
    assert event["credentialDigest"] == dpp_vc.credential_digest(event["credential"])
    assert event["epcisEvent"] == vc["credentialSubject"][0]  # lo decodificado es lo firmado
    assert event["epcisEvent"]["epcList"] == [product_id]


def test_history_reveals_nothing_about_the_citizen(client, citizen, world):  # noqa: F811
    product_id = recycle(client, citizen)
    body = events_of(client, product_id).text
    with world.connect() as conn:
        session_id = conn.execute(text("SELECT session_id::text FROM recycling_sessions")).scalar_one()
    assert citizen["id"] not in body and session_id not in body


def test_only_the_events_of_that_dpp(client, citizen, world):  # noqa: F811
    recycled = recycle(client, citizen)
    other = new_dpp(client)
    assert len(events_of(client, recycled).json()) == 1
    assert events_of(client, other).json() == []
