"""POST /dpp/{id}/events: eventos de la cadena de suministro (DTE firmados). Ver README §5.

Un test por cada paso de addDppEvent en openapi.yaml y por cada fila de la tabla de transiciones.
Entidades: DEMO (fabricante + logística, la de examples/), una tienda (RETAILER), un fabricante
"puro" y el punto limpio de test_recycling.
"""
from __future__ import annotations

import copy
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import text

from app.security.credentials import dpp_vc
from test_entities_dpp import (DEMO_DID, DEMO_DPP_ID, DEMO_ID, DEMO_KEY, V1_JWT, _hostile, b64json,
                               insert_entity, new_vc, post_dpp, sign)
from test_recycling import (MANUFACTURER, POINT, POINT_ID, bearer, deposit_body, dpp_status,  # noqa: F401
                            insert_citizen, new_dpp, open_session, post_deposit, world)

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
SHIPPED_JWT = (EXAMPLES / "dte-shipped-example.vc.jwt").read_text()
RECYCLED_JWT = (EXAMPLES / "dte-recycled-example.vc.jwt").read_text()
SHIPPED_VC = json.loads((EXAMPLES / "dte-shipped-example.vc.json").read_text())

SHOP_ID = "55555555-6666-4777-8888-999999999999"
SHOP_KEY = ec.generate_private_key(ec.SECP256K1())
MAKER_ID = "66666666-7777-4888-8999-aaaaaaaaaaaa"  # solo MANUFACTURER
MAKER_KEY = ec.generate_private_key(ec.SECP256K1())
POINT_KEY = ec.generate_private_key(ec.SECP256K1())

DEMO = MANUFACTURER  # token de DEMO con rol MANUFACTURER (la entidad tiene también LOGISTICS)
SHOP = bearer(str(uuid4()), ["RETAILER"], SHOP_ID)
MAKER = bearer(str(uuid4()), ["MANUFACTURER"], MAKER_ID)

STEPS = {
    "SHIPPED": ("shipping", "in_transit"),
    "RECEIVED": ("receiving", "sellable_accessible"),
    "SOLD": ("retail_selling", "retail_sold"),
    "REUSED": ("https://api.ecochain.local/voc/bizstep/refilling", "active"),
    "RECYCLED": ("collecting", "recycled"),
}
KEYS = {DEMO_ID: DEMO_KEY, SHOP_ID: SHOP_KEY, MAKER_ID: MAKER_KEY}
_clock = [datetime.now(timezone.utc) - timedelta(hours=2)]


def next_time() -> str:
    """Cada evento, un minuto después del anterior (el orden temporal también se comprueba)."""
    _clock[0] += timedelta(minutes=1)
    return _clock[0].replace(microsecond=0).isoformat()


@pytest.fixture
def chain(world):
    insert_entity(world, SHOP_ID, SHOP_KEY.public_key(), roles="{RETAILER}")
    insert_entity(world, MAKER_ID, MAKER_KEY.public_key(), roles="{MANUFACTURER}")
    _clock[0] = datetime.now(timezone.utc) - timedelta(hours=2)
    return world


def dte(product_id, event_type="SHIPPED", entity_id=DEMO_ID, key=None, sign_as=None, event_time=None,
        **event_fields) -> str:
    """DTE firmado. sign_as: firmar con la clave de otra entidad (el emisor sigue siendo entity_id)."""
    did = dpp_vc.did_for_entity(entity_id)
    event_id = str(uuid4())
    biz_step, disposition = STEPS[event_type]
    vc = copy.deepcopy(SHIPPED_VC)
    vc["id"] = f"https://api.ecochain.local/v1/dpp/{product_id.rsplit('/', 1)[1]}/events/{event_id}"
    vc["issuer"] = {"type": ["Party"], "id": did, "name": "Empresa"}
    vc["validFrom"] = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    event = vc["credentialSubject"][0]
    event.update({"eventID": f"urn:uuid:{event_id}", "eventTime": event_time or next_time(),
                  "eventTimeZoneOffset": "+00:00", "epcList": [product_id], "bizStep": biz_step,
                  "disposition": disposition, "sourceList": [{"type": "possessing_party", "source": did}],
                  **event_fields})
    return dpp_vc.issue_vc(vc, key or KEYS[sign_as or entity_id], f"{did}#key-1")


def post_event(client, product_id, jwt, headers=DEMO, content_type="application/vc+jwt"):
    return client.post(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}/events", content=jwt,
                       headers={"Content-Type": content_type, **headers})


def history(client, product_id) -> list[dict]:
    r = client.get(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}/events")
    assert r.status_code == 200, r.text
    return r.json()


def advance(client, product_id, *events) -> None:
    who = {"SHIPPED": (DEMO_ID, DEMO), "RECEIVED": (SHOP_ID, SHOP), "SOLD": (SHOP_ID, SHOP),
           "REUSED": (DEMO_ID, DEMO)}
    for event_type in events:
        entity_id, headers = who[event_type]
        r = post_event(client, product_id, dte(product_id, event_type, entity_id), headers)
        assert r.status_code == 201, r.text


def assert_400(response, check=None, text_in_detail=None):
    assert response.status_code == 400, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    if check:
        assert body["checks"][check] is False
    if text_in_detail:
        assert text_in_detail in body["detail"]


# --- Camino feliz ---------------------------------------------------------------------------------

def test_example_dte_is_accepted_byte_by_byte(client, chain):
    assert post_dpp(client, V1_JWT, DEMO).status_code == 201
    product_id = f"https://id.ecochain.local/dpp/{DEMO_DPP_ID}"
    r = post_event(client, product_id, SHIPPED_JWT)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["credential"] == SHIPPED_JWT
    assert body["credentialDigest"] == dpp_vc.credential_digest(SHIPPED_JWT)
    assert body["eventId"] == "9a7b1c2d-3e4f-4a5b-8c6d-7e8f9a0b1c2d"  # el eventID del DTE
    assert (body["type"], body["previousStatus"], body["newStatus"]) == ("SHIPPED", "MANUFACTURED", "IN_TRANSIT")
    assert body["actorEntityId"] == DEMO_ID and body["issuerDid"] == DEMO_DID
    assert body["epcisEvent"]["bizStep"] == "shipping"
    assert body["txHash"] is None
    assert dpp_status(client, product_id) == "IN_TRANSIT"
    assert history(client, product_id) == [body]


def test_full_supply_chain_then_recycling(client, chain):
    product_id = new_dpp(client)
    advance(client, product_id, "SHIPPED", "RECEIVED", "SOLD", "REUSED", "SHIPPED", "RECEIVED", "SOLD")
    citizen = insert_citizen(chain)
    open_session(client, citizen)
    assert post_deposit(client, deposit_body(product_id)).json()["result"] == "ACCEPTED"

    events = history(client, product_id)
    assert [(e["type"], e["previousStatus"], e["newStatus"]) for e in events] == [
        ("SHIPPED", "MANUFACTURED", "IN_TRANSIT"), ("RECEIVED", "IN_TRANSIT", "IN_STORE"),
        ("SOLD", "IN_STORE", "SOLD"), ("REUSED", "SOLD", "REUSED"), ("SHIPPED", "REUSED", "IN_TRANSIT"),
        ("RECEIVED", "IN_TRANSIT", "IN_STORE"), ("SOLD", "IN_STORE", "SOLD"), ("RECYCLED", "SOLD", "RECYCLED"),
    ]
    assert dpp_status(client, product_id) == "RECYCLED"


def test_shipping_back_from_the_store(client, chain):
    product_id = new_dpp(client)
    advance(client, product_id, "SHIPPED", "RECEIVED", "SHIPPED")
    assert dpp_status(client, product_id) == "IN_TRANSIT"


def test_stored_row_matches_the_credential(client, chain):
    product_id = new_dpp(client)
    jwt = dte(product_id, readPoint={"id": "https://id.ecochain.local/facility/almacen-1"})
    event_id = post_event(client, product_id, jwt).json()["eventId"]
    with chain.connect() as conn:
        row = conn.execute(text("SELECT credential_jwt, read_point, occurred_at, issuer_did FROM lifecycle_events "
                                "WHERE event_id = CAST(:id AS uuid)"), {"id": event_id}).one()
    event = json.loads(dpp_vc.b64u_dec(jwt.split(".")[1]))["credentialSubject"][0]
    assert row.credential_jwt == jwt
    assert row.read_point == "https://id.ecochain.local/facility/almacen-1"
    assert row.occurred_at == datetime.fromisoformat(event["eventTime"])
    assert row.issuer_did == DEMO_DID


# --- Autenticación y roles ---------------------------------------------------------------------------

def test_requires_token(client, chain):
    product_id = new_dpp(client)
    r = client.post(f"/v1/dpp/{product_id.rsplit('/', 1)[1]}/events", content=dte(product_id),
                    headers={"Content-Type": "application/vc+jwt"})
    assert r.status_code == 401


@pytest.mark.parametrize("roles", [["CITIZEN"], ["ADMIN"], ["RECYCLING_POINT"]])
def test_roles_outside_the_supply_chain_are_403(client, chain, roles):
    product_id = new_dpp(client)
    entity = POINT_ID if roles == ["RECYCLING_POINT"] else None
    assert post_event(client, product_id, dte(product_id), bearer(str(uuid4()), roles, entity)).status_code == 403


@pytest.mark.parametrize("event_type, entity_id, headers, previous", [
    ("SHIPPED", SHOP_ID, SHOP, []),                      # la tienda no envía
    ("RECEIVED", MAKER_ID, MAKER, ["SHIPPED"]),          # el fabricante puro no recibe
    ("SOLD", DEMO_ID, DEMO, ["SHIPPED", "RECEIVED"]),    # ni fabricante ni logística venden
    ("REUSED", SHOP_ID, SHOP, ["SHIPPED", "RECEIVED", "SOLD"]),  # solo el fabricante rellena
])
def test_role_must_allow_the_event(client, chain, event_type, entity_id, headers, previous):
    product_id = new_dpp(client)
    advance(client, product_id, *previous)
    r = post_event(client, product_id, dte(product_id, event_type, entity_id), headers)
    assert r.status_code == 403, r.text
    assert len(history(client, product_id)) == len(previous)


def test_logistics_role_comes_from_the_db_not_the_token(client, chain):
    """El token de DEMO solo dice MANUFACTURER, pero la entidad también es LOGISTICS: puede recibir."""
    product_id = new_dpp(client)
    advance(client, product_id, "SHIPPED")
    assert post_event(client, product_id, dte(product_id, "RECEIVED")).status_code == 201


def maker_dpp(client) -> str:
    """Un DPP cuyo fabricante es MAKER (no DEMO)."""
    did = dpp_vc.did_for_entity(MAKER_ID)
    r = post_dpp(client, sign(new_vc(did=did), MAKER_KEY, did), MAKER)
    assert r.status_code == 201, r.text
    return r.json()["productId"]


def test_pure_manufacturer_cannot_ship_a_dpp_of_another_manufacturer(client, chain):
    product_id = new_dpp(client)  # de DEMO
    r = post_event(client, product_id, dte(product_id, "SHIPPED", MAKER_ID), MAKER)
    assert r.status_code == 404, r.text  # ajeno → 404 (anti-IDOR), como en POST /versions
    assert history(client, product_id) == []


def test_pure_manufacturer_cannot_refill_a_dpp_of_another_manufacturer(client, chain):
    product_id = new_dpp(client)
    advance(client, product_id, "SHIPPED", "RECEIVED", "SOLD")
    assert post_event(client, product_id, dte(product_id, "REUSED", MAKER_ID), MAKER).status_code == 404


def test_pure_manufacturer_ships_its_own_dpp(client, chain):
    product_id = maker_dpp(client)
    assert post_event(client, product_id, dte(product_id, "SHIPPED", MAKER_ID), MAKER).status_code == 201


def test_logistics_role_ships_any_dpp(client, chain):
    """DEMO también es LOGISTICS: puede enviar un DPP de otro fabricante (seguridad.md §2.3, suma de roles)."""
    product_id = maker_dpp(client)
    assert post_event(client, product_id, dte(product_id, "SHIPPED", DEMO_ID), DEMO).status_code == 201


def test_logistics_role_does_not_allow_refilling_a_dpp_of_another_manufacturer(client, chain):
    product_id = maker_dpp(client)
    advance(client, product_id, "SHIPPED", "RECEIVED", "SOLD")
    assert post_event(client, product_id, dte(product_id, "REUSED", DEMO_ID), DEMO).status_code == 404


def test_entity_that_lost_its_roles_in_db_is_403(client, chain):
    product_id = new_dpp(client)
    with chain.begin() as conn:
        conn.execute(text("UPDATE entities SET roles = '{RECYCLING_POINT}' WHERE entity_id = CAST(:id AS uuid)"),
                     {"id": SHOP_ID})
    advance(client, product_id, "SHIPPED")
    assert post_event(client, product_id, dte(product_id, "RECEIVED", SHOP_ID), SHOP).status_code == 403


def test_inactive_entity_is_403(client, chain):
    product_id = new_dpp(client)
    with chain.begin() as conn:
        conn.execute(text("UPDATE entities SET active = false WHERE entity_id = CAST(:id AS uuid)"), {"id": DEMO_ID})
    assert post_event(client, product_id, dte(product_id)).status_code == 403
    assert history(client, product_id) == []


def test_recycling_cannot_be_registered_here(client, chain):
    product_id = new_dpp(client)
    r = post_event(client, product_id, dte(product_id, "RECYCLED"))
    assert r.status_code == 403, r.text
    assert dpp_status(client, product_id) == "MANUFACTURED"


def test_platform_signed_dte_cannot_be_uploaded(client, chain):
    assert post_dpp(client, V1_JWT, DEMO).status_code == 201
    r = post_event(client, f"https://id.ecochain.local/dpp/{DEMO_DPP_ID}", RECYCLED_JWT)
    assert_400(r, "issuerIsActor")
    assert r.json()["checks"]["didResolved"] is False


# --- Transiciones y orden -----------------------------------------------------------------------------

@pytest.mark.parametrize("event_type, entity_id, headers, previous", [
    ("RECEIVED", SHOP_ID, SHOP, []),                     # recibir algo que no se ha enviado
    ("SOLD", SHOP_ID, SHOP, []),
    ("SOLD", SHOP_ID, SHOP, ["SHIPPED"]),                # vender lo que aún está en camino
    ("REUSED", DEMO_ID, DEMO, ["SHIPPED", "RECEIVED"]),  # rellenar lo que no se ha vendido
    ("SHIPPED", DEMO_ID, DEMO, ["SHIPPED"]),             # enviar dos veces
    ("SHIPPED", DEMO_ID, DEMO, ["SHIPPED", "RECEIVED", "SOLD"]),  # lo vendido ya no se envía
])
def test_invalid_transition_is_409(client, chain, event_type, entity_id, headers, previous):
    product_id = new_dpp(client)
    advance(client, product_id, *previous)
    r = post_event(client, product_id, dte(product_id, event_type, entity_id), headers)
    assert r.status_code == 409, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    assert len(history(client, product_id)) == len(previous)


def test_recycled_dpp_admits_no_more_events(client, chain):
    product_id = new_dpp(client)
    citizen = insert_citizen(chain)
    open_session(client, citizen)
    assert post_deposit(client, deposit_body(product_id)).json()["result"] == "ACCEPTED"
    assert post_event(client, product_id, dte(product_id)).status_code == 409


def test_event_time_in_the_future_is_400(client, chain):
    product_id = new_dpp(client)
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(microsecond=0).isoformat()
    assert_400(post_event(client, product_id, dte(product_id, event_time=future)), text_in_detail="futuro")


def test_event_time_before_the_last_event_is_400(client, chain):
    product_id = new_dpp(client)
    advance(client, product_id, "SHIPPED")
    earlier = (_clock[0] - timedelta(minutes=30)).isoformat()
    r = post_event(client, product_id, dte(product_id, "RECEIVED", event_time=earlier))
    assert_400(r, text_in_detail="anterior")
    assert dpp_status(client, product_id) == "IN_TRANSIT"


def test_event_time_without_offset_is_400(client, chain):
    product_id = new_dpp(client)
    naive = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(tzinfo=None, microsecond=0).isoformat()
    assert post_event(client, product_id, dte(product_id, event_time=naive)).status_code == 400


# --- La credencial ---------------------------------------------------------------------------------------

def test_unknown_dpp_is_404(client, chain):
    product_id = f"https://id.ecochain.local/dpp/{uuid4()}"
    assert post_event(client, product_id, dte(product_id)).status_code == 404


def test_issuer_must_be_the_authenticated_entity(client, chain):
    product_id = new_dpp(client)
    r = post_event(client, product_id, dte(product_id, "SHIPPED", SHOP_ID), DEMO)  # firma la tienda, sube DEMO
    assert_400(r, "issuerIsActor")


def test_signature_with_another_key_is_400(client, chain):
    product_id = new_dpp(client)
    assert_400(post_event(client, product_id, dte(product_id, sign_as=MAKER_ID)), "signatureValid")


def test_tampered_payload_is_400(client, chain):
    product_id = new_dpp(client)
    header, payload, signature = dte(product_id).split(".")
    vc = json.loads(dpp_vc.b64u_dec(payload))
    vc["credentialSubject"][0]["disposition"] = "retail_sold"
    assert_400(post_event(client, product_id, f"{header}.{b64json(vc)}.{signature}"), "signatureValid")


def test_a_dpp_is_not_an_event(client, chain):
    product_id = new_dpp(client)
    assert_400(post_event(client, product_id, V1_JWT), "schemaValid")


@pytest.mark.parametrize("case", ["OTHER", "SAME_TWICE", "SAME_AND_OTHER"])
def test_epc_list_must_be_only_this_dpp(client, chain, case):
    product_id = new_dpp(client)
    other = new_dpp(client)
    epc_list = {"OTHER": [other], "SAME_TWICE": [product_id, product_id],
                "SAME_AND_OTHER": [product_id, other]}[case]
    assert_400(post_event(client, product_id, dte(product_id, epcList=epc_list)), text_in_detail="epcList")
    assert history(client, other) == []


def test_exactly_one_event_per_credential(client, chain):
    product_id = new_dpp(client)
    vc = json.loads(dpp_vc.b64u_dec(dte(product_id).split(".")[1]))
    vc["credentialSubject"].append({**vc["credentialSubject"][0], "eventID": f"urn:uuid:{uuid4()}"})
    jwt = dpp_vc.issue_vc(vc, DEMO_KEY, f"{DEMO_DID}#key-1")
    assert_400(post_event(client, product_id, jwt), text_in_detail="exactamente un evento")


def test_unknown_biz_step_is_400(client, chain):
    product_id = new_dpp(client)
    assert_400(post_event(client, product_id, dte(product_id, bizStep="shipping", disposition="active")),
               text_in_detail="bizStep")


def test_same_credential_twice_is_409(client, chain):
    product_id = new_dpp(client)
    same_time = next_time()  # todos a la misma hora: así el reenvío no lo para el orden temporal
    jwt = dte(product_id, event_time=same_time)
    assert post_event(client, product_id, jwt).status_code == 201
    for event_type, entity_id, headers in [("RECEIVED", SHOP_ID, SHOP), ("SOLD", SHOP_ID, SHOP),
                                           ("REUSED", DEMO_ID, DEMO)]:  # vuelve a admitir SHIPPED
        r = post_event(client, product_id, dte(product_id, event_type, entity_id, event_time=same_time), headers)
        assert r.status_code == 201, r.text
    r = post_event(client, product_id, jwt)
    assert r.status_code == 409, r.text
    assert dpp_status(client, product_id) == "REUSED"


def test_same_event_id_twice_is_409(client, chain):
    product_id = new_dpp(client)
    event_id = f"urn:uuid:{uuid4()}"
    assert post_event(client, product_id, dte(product_id, eventID=event_id)).status_code == 201
    advance(client, product_id, "RECEIVED", "SOLD", "REUSED")
    assert post_event(client, product_id, dte(product_id, eventID=event_id)).status_code == 409


@pytest.mark.parametrize("content_type", ["application/json", "text/plain"])
def test_wrong_content_type_is_415(client, chain, content_type):
    product_id = new_dpp(client)
    assert post_event(client, product_id, dte(product_id), content_type=content_type).status_code == 415


@pytest.mark.parametrize("payload", [
    {"credentialSubject": "x"}, {"credentialSubject": [{"epcList": "x"}]}, [], "texto", {"issuer": 5},
])
def test_hostile_credentials_are_400_never_500(client, chain, payload):
    product_id = new_dpp(client)
    header = {"alg": "ES256K", "typ": "vc+jwt", "kid": f"{DEMO_DID}#key-1"}
    assert post_event(client, product_id, _hostile(header, payload)).status_code == 400


def test_hostile_but_signed_subject_is_400_never_500(client, chain):
    """Firmado de verdad por DEMO pero sin pasar el esquema: no debe llegar a leer los campos."""
    product_id = new_dpp(client)
    vc = json.loads(dpp_vc.b64u_dec(dte(product_id).split(".")[1]))
    vc["credentialSubject"][0]["readPoint"] = "no-es-un-objeto"
    assert_400(post_event(client, product_id, dpp_vc.issue_vc(vc, DEMO_KEY, f"{DEMO_DID}#key-1")), "schemaValid")


# --- Concurrencia -----------------------------------------------------------------------------------------

def test_concurrent_events_cannot_start_from_the_same_status(client, chain):
    """Dos envíos a la vez del mismo envase: uno 201 y el otro 409, nunca dos eventos.

    Se retiene la fila del DPP desde otra conexión para que las dos peticiones se solapen de verdad:
    sin el bloqueo del endpoint, ambas leerían MANUFACTURED y las dos se registrarían.
    """
    product_id = new_dpp(client)
    jwts = [dte(product_id), dte(product_id)]
    release = threading.Event()

    def hold_row():
        with chain.begin() as conn:
            conn.execute(text("SELECT 1 FROM dpps WHERE product_id = :p FOR UPDATE"), {"p": product_id})
            release.wait(5)

    holder = threading.Thread(target=hold_row)
    holder.start()
    time.sleep(0.2)
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(post_event, client, product_id, jwt) for jwt in jwts]
        time.sleep(0.5)
        release.set()
        codes = sorted(f.result().status_code for f in futures)
    holder.join()
    assert codes == [201, 409]
    assert len(history(client, product_id)) == 1


# --- Los ejemplos de examples/ ------------------------------------------------------------------------------

CAL_JORDI_ID = "31c3ba83-5a6c-4083-9a37-d9a60bd266ed"  # tienda de la demo (migración 0003)
CAL_JORDI_JWK = json.loads((EXAMPLES / "demo-keys" / f"{CAL_JORDI_ID}.private.jwk").read_text())


def test_example_chain_is_accepted_byte_by_byte(client, chain):
    """DPP → envío (Hacendado) → recepción y venta (Cal Jordi) → reciclaje: lo que se enseña en la demo."""
    insert_entity(chain, CAL_JORDI_ID, dpp_vc.key_from_jwk(CAL_JORDI_JWK).public_key(), roles="{RETAILER}")
    cal_jordi = bearer(str(uuid4()), ["RETAILER"], CAL_JORDI_ID)
    product_id = f"https://id.ecochain.local/dpp/{DEMO_DPP_ID}"
    assert post_dpp(client, V1_JWT, DEMO).status_code == 201
    for name, headers in [("shipped", DEMO), ("received", cal_jordi), ("sold", cal_jordi)]:
        jwt = (EXAMPLES / f"dte-{name}-example.vc.jwt").read_text()
        r = post_event(client, product_id, jwt, headers)
        assert r.status_code == 201, (name, r.text)
        assert r.json()["credential"] == jwt
    open_session(client, insert_citizen(chain))
    assert post_deposit(client, deposit_body(product_id)).json()["result"] == "ACCEPTED"
    assert [e["newStatus"] for e in history(client, product_id)] == ["IN_TRANSIT", "IN_STORE", "SOLD", "RECYCLED"]
