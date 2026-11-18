"""Entidades, DID documents y DPP (issue 9). Un test por cada regla de seguridad.md §1.2 y §2.3.

Dos fabricantes de partida:
  - DEMO: el de examples/ (id y clave fijos), para probar con los JWT de ejemplo byte a byte.
  - OTRO: clave recién generada, para los casos de "credencial de otra entidad".
"""
from __future__ import annotations

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import text

from app import config
from app.security.credentials import dpp_vc
from app.security.tokens import create_access_token

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
KEYS = EXAMPLES / "demo-keys"
DEMO_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"
DEMO_DID = dpp_vc.did_for_entity(DEMO_ID)
DEMO_DPP_ID = "6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12"
DEMO_JWK = json.loads((KEYS / f"{DEMO_ID}.private.jwk").read_text())
DEMO_KEY = dpp_vc.key_from_jwk(DEMO_JWK)
EXAMPLE_VC = json.loads((EXAMPLES / "dpp-example.vc.json").read_text())
V1_JWT = (EXAMPLES / "dpp-example.vc.jwt").read_text()
V2_JWT = (EXAMPLES / "dpp-example.v2.vc.jwt").read_text()
OTHER_ID = "11111111-2222-4333-8444-555555555555"
OTHER_DID = dpp_vc.did_for_entity(OTHER_ID)
OTHER_KEY = ec.generate_private_key(ec.SECP256K1())


def auth(roles, entity_id=None):
    """Token válido sin pasar por el login (el límite de intentos no pinta nada aquí)."""
    token = create_access_token(str(uuid4()), list(roles), entity_id)
    return {"Authorization": f"Bearer {token}"}


MANUFACTURER = auth(["MANUFACTURER"], DEMO_ID)
OTHER_MANUFACTURER = auth(["MANUFACTURER"], OTHER_ID)
LOGISTICS = auth(["LOGISTICS"], OTHER_ID)
POINT = auth(["RECYCLING_POINT"], OTHER_ID)
CITIZEN = auth(["CITIZEN"])
ADMIN = auth(["ADMIN"])


def insert_entity(db, entity_id, key, roles="{MANUFACTURER,LOGISTICS}", active=True):
    with db.begin() as conn:
        conn.execute(text("""
            INSERT INTO entities (entity_id, name, roles, did, public_jwk, eth_address, active)
            VALUES (CAST(:id AS uuid), 'Empresa', CAST(:roles AS entity_role[]), :did,
                    CAST(:jwk AS jsonb), :eth, :active)
        """), {"id": entity_id, "roles": roles, "did": dpp_vc.did_for_entity(entity_id),
               "jwk": json.dumps(dpp_vc.public_jwk(key)),
               "eth": dpp_vc.eth_address(key).lower(), "active": active})


@pytest.fixture
def entities(db):
    insert_entity(db, DEMO_ID, DEMO_KEY.public_key())
    insert_entity(db, OTHER_ID, OTHER_KEY.public_key())
    return db


def new_vc(did=DEMO_DID, dpp_id=None, **top_level):
    """El DPP de ejemplo como credencial nueva: otro envase y, si se pide, otro emisor."""
    dpp_id = dpp_id or str(uuid4())
    raw = json.dumps(EXAMPLE_VC, ensure_ascii=False).replace(DEMO_DPP_ID, dpp_id).replace(DEMO_DID, did)
    return {**json.loads(raw), **top_level}


def sign(vc, key=DEMO_KEY, did=DEMO_DID):
    return dpp_vc.issue_vc(vc, key, f"{did}#key-1")


def post_dpp(client, jwt, headers=MANUFACTURER):
    return client.post("/v1/dpp", content=jwt, headers={"Content-Type": "application/vc+jwt", **headers})


def post_version(client, dpp_id, jwt, headers=MANUFACTURER):
    return client.post(f"/v1/dpp/{dpp_id}/versions", content=jwt,
                       headers={"Content-Type": "application/vc+jwt", **headers})


def b64json(value) -> str:
    return dpp_vc.b64u(json.dumps(value).encode())


def assert_rejected(response, check=None):
    assert response.status_code == 400, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    if check:
        body = response.json()
        assert body["checks"][check] is False
        assert check in body["detail"]


# --- Entidades --------------------------------------------------------------------------------

def jwk_of(key=None):
    return dpp_vc.public_jwk((key or ec.generate_private_key(ec.SECP256K1())).public_key())


def entity_body(**overrides):
    return {"name": "Reciclajes Sants", "roles": ["RECYCLING_POINT"], "publicKeyJwk": jwk_of(), **overrides}


def test_create_entity_assigns_did_and_derives_address(client, db):
    key = ec.generate_private_key(ec.SECP256K1())
    r = client.post("/v1/entities", headers=ADMIN, json=entity_body(
        publicKeyJwk=jwk_of(key), roles=["MANUFACTURER", "LOGISTICS"],
        registeredId="B12345678", location="Barcelona"))
    assert r.status_code == 201, r.text
    entity = r.json()
    assert entity["did"] == dpp_vc.did_for_entity(entity["entityId"])
    assert entity["ethAddress"] == dpp_vc.eth_address(key.public_key()).lower()
    assert entity["roles"] == ["MANUFACTURER", "LOGISTICS"] and entity["active"] is True
    assert entity["registeredId"] == "B12345678" and entity["location"] == "Barcelona"


def test_optional_entity_fields_are_omitted_not_null(client, db):
    entity = client.post("/v1/entities", headers=ADMIN, json=entity_body()).json()
    assert "registeredId" not in entity and "location" not in entity  # el contrato no los hace anulables


def test_get_entity_is_public(client, db):
    entity = client.post("/v1/entities", headers=ADMIN, json=entity_body()).json()
    assert client.get(f"/v1/entities/{entity['entityId']}").json() == entity
    assert client.get(f"/v1/entities/{uuid4()}").status_code == 404


def test_create_entity_requires_admin(client, db):
    assert client.post("/v1/entities", json=entity_body()).status_code == 401
    for headers in (CITIZEN, MANUFACTURER, POINT):
        assert client.post("/v1/entities", headers=headers, json=entity_body()).status_code == 403


@pytest.mark.parametrize("overrides", [
    {"roles": []},
    {"roles": ["MANUFACTURER", "MANUFACTURER"]},
    {"roles": ["ADMIN"]},                      # ADMIN y CITIZEN no son roles de entidad
    {"name": "  "},
    {"did": "did:web:evil.example"},           # el DID lo asigna el servidor
    {"active": False},
    {"publicKeyJwk": {"kty": "EC", "crv": "P-256", "x": "A" * 43, "y": "A" * 43}},
    {"publicKeyJwk": {"kty": "EC", "crv": "secp256k1", "x": "corta", "y": "corta"}},
])
def test_create_entity_invalid_body_422(client, db, overrides):
    assert client.post("/v1/entities", headers=ADMIN, json=entity_body(**overrides)).status_code == 422


def test_create_entity_rejects_private_key(client, db):
    with_private = {**jwk_of(DEMO_KEY), "d": DEMO_JWK["d"]}
    r = client.post("/v1/entities", headers=ADMIN, json=entity_body(publicKeyJwk=with_private))
    assert r.status_code == 422
    assert DEMO_JWK["d"] not in r.text


def test_create_entity_rejects_point_outside_curve(client, db):
    jwk = {**jwk_of(), "y": dpp_vc.b64u((1).to_bytes(32, "big"))}
    r = client.post("/v1/entities", headers=ADMIN, json=entity_body(publicKeyJwk=jwk))
    assert r.status_code == 422


def test_create_entity_duplicate_key_409(client, db):
    jwk = jwk_of()
    assert client.post("/v1/entities", headers=ADMIN, json=entity_body(publicKeyJwk=jwk)).status_code == 201
    assert client.post("/v1/entities", headers=ADMIN, json=entity_body(publicKeyJwk=jwk)).status_code == 409


# --- PATCH /entities/{id} -------------------------------------------------------------------------

def patch_entity(client, entity_id, body, headers=ADMIN):
    return client.patch(f"/v1/entities/{entity_id}", headers=headers, json=body)


def test_update_entity_changes_only_what_is_sent(client, db):
    created = client.post("/v1/entities", headers=ADMIN, json=entity_body(
        registeredId="B12345678", location="Barcelona")).json()
    # Un comercio que empieza a reciclar: se le añade un rol (el ejemplo del contrato)
    r = patch_entity(client, created["entityId"], {"roles": ["RETAILER", "RECYCLING_POINT"]})
    assert r.status_code == 200, r.text
    assert r.json() == {**created, "roles": ["RETAILER", "RECYCLING_POINT"]}

    r = patch_entity(client, created["entityId"], {"name": "  Sants Recicla ", "location": "Sants",
                                                   "active": False})
    assert r.json() == {**created, "roles": ["RETAILER", "RECYCLING_POINT"], "name": "Sants Recicla",
                        "location": "Sants", "active": False}
    assert client.get(f"/v1/entities/{created['entityId']}").json() == r.json()


def test_update_entity_keeps_identity(client, db):
    # El DID, la clave y la dirección no cambian: las credenciales firmadas siguen verificándose
    created = client.post("/v1/entities", headers=ADMIN, json=entity_body()).json()
    did_before = client.get(f"/v1/entities/{created['entityId']}/did.json").json()
    patch_entity(client, created["entityId"], {"name": "Otro nombre", "roles": ["LOGISTICS"]})
    assert client.get(f"/v1/entities/{created['entityId']}/did.json").json() == did_before


def test_update_entity_requires_admin(client, entities):
    body = {"roles": ["MANUFACTURER", "LOGISTICS", "RECYCLING_POINT"]}
    assert client.patch(f"/v1/entities/{DEMO_ID}", json=body).status_code == 401
    # Ni siquiera la propia entidad puede darse roles
    for headers in (CITIZEN, MANUFACTURER, POINT, auth(["MANUFACTURER", "LOGISTICS"], DEMO_ID)):
        assert patch_entity(client, DEMO_ID, body, headers).status_code == 403
    assert client.get(f"/v1/entities/{DEMO_ID}").json()["roles"] == ["MANUFACTURER", "LOGISTICS"]


def test_update_unknown_entity_404(client, db):
    r = patch_entity(client, uuid4(), {"name": "Nadie"})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    assert patch_entity(client, "no-es-un-uuid", {"name": "Nadie"}).status_code == 422


@pytest.mark.parametrize("body", [
    {},                                         # minProperties: 1
    {"name": None}, {"roles": None}, {"location": None}, {"active": None},  # no anulables
    {"name": "  "}, {"name": "x" * 201}, {"location": "x" * 201},
    {"roles": []}, {"roles": ["MANUFACTURER", "MANUFACTURER"]}, {"roles": ["ADMIN"]}, {"roles": ["CITIZEN"]},
    {"active": "false"}, {"active": 0},
    {"did": "did:web:evil.example"},            # identidad: no se cambia por aquí
    {"publicKeyJwk": {"kty": "EC", "crv": "secp256k1", "x": "A" * 43, "y": "A" * 43}},
    {"ethAddress": "0x" + "0" * 40}, {"registeredId": "B00000000"}, {"entityId": str(uuid4())},
])
def test_update_entity_invalid_body_422(client, entities, body):
    before = client.get(f"/v1/entities/{DEMO_ID}").json()
    assert patch_entity(client, DEMO_ID, body).status_code == 422
    assert client.get(f"/v1/entities/{DEMO_ID}").json() == before


def test_removed_role_stops_working_with_old_token(client, entities):
    # El token de MANUFACTURER sigue siendo válido (15 min), pero la BD manda
    assert patch_entity(client, DEMO_ID, {"roles": ["LOGISTICS"]}).status_code == 200
    r = post_dpp(client, V1_JWT)
    assert r.status_code == 403
    # Devolverle el rol lo arregla sin tocar el token
    assert patch_entity(client, DEMO_ID, {"roles": ["MANUFACTURER"]}).status_code == 200
    assert post_dpp(client, V1_JWT).status_code == 201


def test_deactivated_entity_cannot_issue(client, entities):
    assert patch_entity(client, DEMO_ID, {"active": False}).status_code == 200
    assert_rejected(post_dpp(client, V1_JWT), "manufacturerActive")
    assert patch_entity(client, DEMO_ID, {"active": True}).status_code == 200
    assert post_dpp(client, V1_JWT).status_code == 201


# --- DID documents ----------------------------------------------------------------------------

def test_entity_did_document_matches_the_demo_file(client, entities):
    r = client.get(f"/v1/entities/{DEMO_ID}/did.json")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/did+json"
    assert r.json() == json.loads((KEYS / f"{DEMO_ID}.did.json").read_text())


def test_entity_did_document_404(client, db):
    assert client.get(f"/v1/entities/{uuid4()}/did.json").status_code == 404


def test_did_document_of_inactive_entity_is_still_served(client, db):
    insert_entity(db, DEMO_ID, DEMO_KEY.public_key(), active=False)
    assert client.get(f"/v1/entities/{DEMO_ID}/did.json").status_code == 200


def test_platform_did_document_is_public_and_has_no_private_key(client):
    r = client.get("/v1/platform/did.json")
    assert r.status_code == 200 and r.headers["content-type"] == "application/did+json"
    assert r.json() == json.loads((KEYS / "platform.did.json").read_text())
    assert '"d"' not in r.text


def test_platform_did_document_without_key_503(client, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM_PRIVATE_JWK", "")
    assert client.get("/v1/platform/did.json").status_code == 503


@pytest.mark.parametrize("bad", ["no es json", json.dumps({"kty": "EC", "crv": "secp256k1"}),
                                 (KEYS / "platform.did.json").read_text()])
def test_app_does_not_start_with_invalid_platform_key(monkeypatch, bad):
    from app.security.credentials import check_platform_key
    monkeypatch.setattr(config, "PLATFORM_PRIVATE_JWK", bad)
    with pytest.raises(RuntimeError):
        check_platform_key()


def test_app_does_not_start_with_public_only_platform_key(monkeypatch):
    from app.security.credentials import check_platform_key
    public_only = {k: v for k, v in json.loads((KEYS / "platform.private.jwk").read_text()).items() if k != "d"}
    monkeypatch.setattr(config, "PLATFORM_PRIVATE_JWK", json.dumps(public_only))
    with pytest.raises(RuntimeError):
        check_platform_key()


# --- POST /dpp: caso normal -------------------------------------------------------------------

def test_register_example_dpp(client, entities):
    r = post_dpp(client, V1_JWT)
    assert r.status_code == 201, r.text
    assert r.headers["location"] == f"/v1/dpp/{DEMO_DPP_ID}"
    record = r.json()
    assert record["dppId"] == DEMO_DPP_ID and record["version"] == 1
    assert record["status"] == "MANUFACTURED" and record["anchorTxHash"] is None
    assert record["productId"] == f"https://id.ecochain.local/dpp/{DEMO_DPP_ID}"
    assert record["credential"] == V1_JWT
    assert record["credentialDigest"] == dpp_vc.credential_digest(V1_JWT)
    assert record["decoded"] == EXAMPLE_VC


def test_credential_is_stored_byte_by_byte_and_columns_are_filled(client, entities):
    post_dpp(client, V1_JWT)
    with entities.connect() as conn:
        row = conn.execute(text("""
            SELECT c.credential_jwt, c.issuer_did, d.batch_number, d.packaging_type, d.manufacturer_id::text AS m
            FROM dpp_credentials c JOIN dpps d USING (dpp_id)
        """)).one()
    assert row.credential_jwt == V1_JWT and row.issuer_did == DEMO_DID and row.m == DEMO_ID
    assert row.batch_number == "L2026-10-A17" and row.packaging_type == "PET_BOTTLE_CLEAR"


def test_full_flow_entity_created_through_the_api(client, db):
    """Alta por la API → el fabricante firma con su clave → registra el DPP → cualquiera lo verifica."""
    key = ec.generate_private_key(ec.SECP256K1())
    entity = client.post("/v1/entities", headers=ADMIN, json=entity_body(
        roles=["MANUFACTURER"], publicKeyJwk=jwk_of(key))).json()
    jwt = sign(new_vc(did=entity["did"]), key, entity["did"])
    assert post_dpp(client, jwt, auth(["MANUFACTURER"], entity["entityId"])).status_code == 201

    # Verificación "desde fuera": solo con lo que publica la API
    document = client.get(f"/v1/entities/{entity['entityId']}/did.json").json()
    schema = json.loads(dpp_vc.DEFAULT_SCHEMA.read_text())
    checks, _, errors = dpp_vc.verify_vc_jwt(jwt, lambda _did: document, schema)
    assert checks.valid, errors


def test_register_duplicate_409(client, entities):
    assert post_dpp(client, V1_JWT).status_code == 201
    assert post_dpp(client, V1_JWT).status_code == 409
    # Otra credencial válida para el mismo envase tampoco
    assert post_dpp(client, sign(new_vc(dpp_id=DEMO_DPP_ID))).status_code == 409


PUBLIC_BASE = "https://alana.shark-caiman.ts.net"


def vc_with_base(base):
    """Un DPP nuevo cuyo QR (credentialSubject.id) está en otro dominio."""
    vc = new_vc()
    item = vc["credentialSubject"]["itemNumber"]
    vc["credentialSubject"]["id"] = f"{base}/dpp/{item}"
    return vc


def test_register_with_configured_public_domain(client, entities, monkeypatch):
    """En VM2 el QR lleva la URL pública (ID_BASE_URL): se abre con la cámara del móvil."""
    monkeypatch.setattr(config, "ID_BASE_URL", PUBLIC_BASE)
    vc = vc_with_base(PUBLIC_BASE)
    r = post_dpp(client, sign(vc))
    assert r.status_code == 201, r.text
    assert r.json()["productId"] == vc["credentialSubject"]["id"]


@pytest.mark.parametrize("base", ["https://id.ecochain.local", "https://otro.example.com"])
def test_register_rejects_domain_other_than_configured(client, entities, monkeypatch, base):
    monkeypatch.setattr(config, "ID_BASE_URL", PUBLIC_BASE)
    r = post_dpp(client, sign(vc_with_base(base)))
    assert_rejected(r)
    assert PUBLIC_BASE in r.json()["errors"][0]


@pytest.mark.parametrize("bad", ["http://id.ecochain.local", "https://id.ecochain.local/", "id.ecochain.local"])
def test_app_does_not_start_with_invalid_id_base_url(monkeypatch, bad):
    monkeypatch.setattr(config, "ID_BASE_URL", bad)
    with pytest.raises(RuntimeError, match="ID_BASE_URL"):
        config.check()


# --- POST /dpp: autorización y formato --------------------------------------------------------

def test_register_requires_token(client, entities):
    assert client.post("/v1/dpp", content=V1_JWT,
                       headers={"Content-Type": "application/vc+jwt"}).status_code == 401


@pytest.mark.parametrize("headers", [CITIZEN, LOGISTICS, POINT, ADMIN])
def test_register_requires_manufacturer_role(client, entities, headers):
    assert post_dpp(client, V1_JWT, headers).status_code == 403


def test_register_rejects_when_entity_lost_the_role_in_db(client, db):
    """El token (hasta 15 min) todavía dice MANUFACTURER, pero la BD ya no."""
    insert_entity(db, DEMO_ID, DEMO_KEY.public_key(), roles="{LOGISTICS}")
    assert post_dpp(client, V1_JWT).status_code == 403


@pytest.mark.parametrize("content_type", ["application/json", "text/plain"])
def test_register_wrong_content_type_415(client, entities, content_type):
    r = client.post("/v1/dpp", content=V1_JWT, headers={"Content-Type": content_type, **MANUFACTURER})
    assert r.status_code == 415


def test_register_content_type_with_parameters_is_accepted(client, entities):
    r = client.post("/v1/dpp", content=V1_JWT,
                    headers={"Content-Type": "application/vc+jwt; charset=utf-8", **MANUFACTURER})
    assert r.status_code == 201


@pytest.mark.parametrize("body", [
    "", "hola", "a.b", "a.b.c.d", V1_JWT + "\n", " " + V1_JWT, "ñ.ñ.ñ",
])
def test_register_not_a_compact_jws_400(client, entities, body):
    assert_rejected(post_dpp(client, body.encode()))


def test_register_too_large_body_400(client, entities):
    assert_rejected(post_dpp(client, b"a" * (config.MAX_CREDENTIAL_BYTES + 1)))


def _hostile(header=None, payload=None, signature="A" * 86):
    header = {"alg": "ES256K", "typ": "vc+jwt", "kid": f"{DEMO_DID}#key-1"} if header is None else header
    return f"{b64json(header)}.{b64json(new_vc() if payload is None else payload)}.{signature}"


@pytest.mark.parametrize("jwt", [
    _hostile(header=[]),                                     # la cabecera no es un objeto
    _hostile(header="texto"),
    _hostile(header={"alg": "ES256K", "typ": "vc+jwt", "kid": 5}),
    _hostile(header={"alg": "ES256K", "typ": "vc+jwt", "kid": "did:web:api.ecochain.local:v1:entities:\x00#k"}),
    _hostile(header={"alg": "ES256K", "typ": "vc+jwt", "kid": "did:web:api.ecochain.local:v1:entities:' OR 1=1 --#k"}),
    _hostile(payload=[]),
    _hostile(payload=7),
    _hostile(payload={"issuer": 5}),
    _hostile(payload={"issuer": DEMO_DID, "credentialSubject": "x"}),
    _hostile(payload={"issuer": DEMO_DID, "credentialSubject": {"relatedParty": ["x"]}}),
    _hostile(payload={"issuer": DEMO_DID, "credentialSubject": {"relatedParty": [{"role": "manufacturer", "party": {"id": []}}]}}),
    _hostile(payload={"issuer": DEMO_DID, "credentialSubject": {"packaging": {"materialUsed": [{"massFraction": "uno"}]}}}),
    _hostile(payload={"issuer": DEMO_DID, "validFrom": 5}),
    "AAAA.AAAA.AAAA",                                        # base64 válido, JSON no
    "e30.e30.e30",                                           # {} . {} . firma corta
    f"{b64json({'alg': 'ES256K', 'typ': 'vc+jwt', 'kid': f'{DEMO_DID}#key-1'})}.{'WyI' * 2000}.AAAA",
])
def test_hostile_credentials_are_400_never_500(client, entities, jwt):
    assert_rejected(post_dpp(client, jwt))


# --- POST /dpp: cada comprobación de la verificación ------------------------------------------

def test_tampered_payload_breaks_the_signature(client, entities):
    header, _, signature = sign(new_vc()).split(".")
    jwt = f"{header}.{b64json(new_vc())}.{signature}"
    assert_rejected(post_dpp(client, jwt), "signatureValid")


def test_other_key_breaks_the_signature(client, entities):
    assert_rejected(post_dpp(client, sign(new_vc(), OTHER_KEY)), "signatureValid")


def test_issuer_must_be_the_authenticated_entity(client, entities):
    """OTRO sube un DPP auténtico firmado por DEMO: firma correcta, pero no es suyo."""
    assert_rejected(post_dpp(client, V1_JWT, OTHER_MANUFACTURER), "issuerIsManufacturer")


def test_issuer_must_be_the_declared_manufacturer(client, entities):
    vc = new_vc()
    vc["credentialSubject"]["relatedParty"][0]["party"]["id"] = OTHER_DID
    assert_rejected(post_dpp(client, sign(vc)), "issuerIsManufacturer")


def test_unknown_issuer_did(client, entities):
    did = dpp_vc.did_for_entity(str(uuid4()))
    assert_rejected(post_dpp(client, sign(new_vc(did=did), did=did)), "didResolved")


def test_kid_of_another_did_is_rejected(client, entities):
    jwt = dpp_vc.issue_vc(new_vc(), OTHER_KEY, f"{OTHER_DID}#key-1")  # issuer DEMO, kid OTRO
    assert_rejected(post_dpp(client, jwt), "headerValid")


@pytest.mark.parametrize("alg, typ", [("HS256", "vc+jwt"), ("none", "vc+jwt"), ("ES256K", "JWT")])
def test_wrong_header_is_rejected(client, entities, alg, typ):
    header = b64json({"alg": alg, "typ": typ, "kid": f"{DEMO_DID}#key-1"})
    _, payload, signature = sign(new_vc()).split(".")
    assert_rejected(post_dpp(client, f"{header}.{payload}.{signature}"), "headerValid")


def test_high_s_signature_is_rejected(client, entities):
    """La misma firma con s → n - s también cuadra en ECDSA: daría otro JWT (y otro digest) válido
    para el mismo contenido. Por eso seguridad.md §1.1 exige low-S, igual que ecrecover."""
    header, payload, signature = sign(new_vc()).split(".")
    raw = dpp_vc.b64u_dec(signature)
    high_s = (dpp_vc.SECP256K1_N - int.from_bytes(raw[32:], "big")).to_bytes(32, "big")
    assert_rejected(post_dpp(client, f"{header}.{payload}.{dpp_vc.b64u(raw[:32] + high_s)}"), "signatureValid")


def test_schema_is_enforced(client, entities):
    vc = new_vc()
    del vc["credentialSubject"]["packaging"]
    assert_rejected(post_dpp(client, sign(vc)), "schemaValid")


def test_mass_fractions_must_sum_one(client, entities):
    vc = new_vc()
    vc["credentialSubject"]["packaging"]["materialUsed"][0]["massFraction"] = 0.01
    assert_rejected(post_dpp(client, sign(vc)), "massFractionsSumToOne")


@pytest.mark.parametrize("dates", [{"validFrom": "2999-01-01T00:00:00Z"},
                                   {"validUntil": "2020-01-01T00:00:00Z"}])
def test_validity_period_is_enforced(client, entities, dates):
    assert_rejected(post_dpp(client, sign(new_vc(**dates))), "withinValidity")


def test_item_number_must_match_product_id(client, entities):
    vc = new_vc()
    vc["credentialSubject"]["itemNumber"] = str(uuid4())
    assert_rejected(post_dpp(client, sign(vc)))


def test_nul_character_is_rejected_not_500(client, entities):
    vc = new_vc()
    vc["credentialSubject"]["batchNumber"] = "L\x00"
    assert_rejected(post_dpp(client, sign(vc)))


def test_inactive_manufacturer_cannot_register(client, db):
    insert_entity(db, DEMO_ID, DEMO_KEY.public_key(), active=False)
    assert_rejected(post_dpp(client, V1_JWT), "manufacturerActive")


def test_rejected_credential_leaves_nothing_in_db(client, entities):
    post_dpp(client, sign(new_vc(), OTHER_KEY))
    with entities.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM dpps")).scalar_one() == 0


# --- GET /dpp/{id} ----------------------------------------------------------------------------

def test_get_dpp_is_public_and_json_by_default(client, entities):
    created = post_dpp(client, V1_JWT).json()
    for headers in ({}, {"Accept": "application/json"}, {"Accept": "*/*"},
                    {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}):  # un navegador
        r = client.get(f"/v1/dpp/{DEMO_DPP_ID}", headers=headers)
        assert r.status_code == 200 and r.json() == created
        assert r.headers["vary"] == "Accept"


@pytest.mark.parametrize("accept", ["application/vc+jwt", "application/json;q=0.5, application/vc+jwt"])
def test_get_dpp_as_jwt_is_byte_identical(client, entities, accept):
    post_dpp(client, V1_JWT)
    r = client.get(f"/v1/dpp/{DEMO_DPP_ID}", headers={"Accept": accept})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vc+jwt"
    assert r.content == V1_JWT.encode()


@pytest.mark.parametrize("accept", ["application/vc+jwt;q=0", "application/json, application/vc+jwt;q=0.5",
                                    "application/vc+jwt;q=nada"])
def test_get_dpp_respects_accept_weights(client, entities, accept):
    post_dpp(client, V1_JWT)
    r = client.get(f"/v1/dpp/{DEMO_DPP_ID}", headers={"Accept": accept})
    assert r.headers["content-type"] == "application/json"


def test_get_dpp_404_and_bad_uuid_422(client, db):
    assert client.get(f"/v1/dpp/{uuid4()}").status_code == 404
    assert client.get("/v1/dpp/no-es-un-uuid").status_code == 422


# --- Versiones --------------------------------------------------------------------------------

def test_new_version_replaces_the_current_one(client, entities):
    v1 = post_dpp(client, V1_JWT).json()
    r = post_version(client, DEMO_DPP_ID, V2_JWT)
    assert r.status_code == 201, r.text
    assert r.headers["location"] == f"/v1/dpp/{DEMO_DPP_ID}/versions/2"
    assert r.json()["version"] == 2 and r.json()["credential"] == V2_JWT
    assert r.json()["credentialDigest"] != v1["credentialDigest"]
    assert r.json()["status"] == "MANUFACTURED"

    assert client.get(f"/v1/dpp/{DEMO_DPP_ID}").json()["version"] == 2
    assert client.get(f"/v1/dpp/{DEMO_DPP_ID}", headers={"Accept": "application/vc+jwt"}).content == V2_JWT.encode()


def test_version_history_and_each_version_byte_by_byte(client, entities):
    post_dpp(client, V1_JWT)
    post_version(client, DEMO_DPP_ID, V2_JWT)
    history = client.get(f"/v1/dpp/{DEMO_DPP_ID}/versions").json()
    assert [v["version"] for v in history] == [1, 2]
    assert history[0]["supersededAt"] is not None and history[1]["supersededAt"] is None
    assert history[0]["credentialDigest"] == dpp_vc.credential_digest(V1_JWT)

    for version, jwt in ((1, V1_JWT), (2, V2_JWT)):
        r = client.get(f"/v1/dpp/{DEMO_DPP_ID}/versions/{version}")
        assert r.status_code == 200 and r.headers["content-type"] == "application/vc+jwt"
        assert r.content == jwt.encode()


@pytest.mark.parametrize("path, status", [
    ("/versions/3", 404), ("/versions/0", 422), ("/versions/99999999999", 422), ("/versions/x", 422),
])
def test_get_version_invalid(client, entities, path, status):
    post_dpp(client, V1_JWT)
    assert client.get(f"/v1/dpp/{DEMO_DPP_ID}{path}").status_code == status


def test_versions_of_unknown_dpp_404(client, db):
    assert client.get(f"/v1/dpp/{uuid4()}/versions").status_code == 404
    assert client.get(f"/v1/dpp/{uuid4()}/versions/1").status_code == 404


def test_new_version_of_another_manufacturers_dpp_is_404(client, entities):
    """Anti-IDOR: mismo 404 que si no existiera."""
    post_dpp(client, V1_JWT)
    theirs = post_version(client, DEMO_DPP_ID, V2_JWT, OTHER_MANUFACTURER)
    missing = post_version(client, uuid4(), V2_JWT, OTHER_MANUFACTURER)
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json() == missing.json()


def test_new_version_requires_manufacturer(client, entities):
    post_dpp(client, V1_JWT)
    assert post_version(client, DEMO_DPP_ID, V2_JWT, LOGISTICS).status_code == 403
    assert client.post(f"/v1/dpp/{DEMO_DPP_ID}/versions", content=V2_JWT,
                       headers={"Content-Type": "application/vc+jwt"}).status_code == 401


def test_new_version_must_be_of_the_same_product(client, entities):
    post_dpp(client, V1_JWT)
    assert_rejected(post_version(client, DEMO_DPP_ID, sign(new_vc())))


def test_new_version_must_have_later_valid_from(client, entities):
    post_dpp(client, V2_JWT)
    assert_rejected(post_version(client, DEMO_DPP_ID, V1_JWT))  # v1 es anterior a v2
    assert_rejected(post_version(client, DEMO_DPP_ID, V2_JWT))  # la misma, tampoco


def test_new_version_goes_through_full_verification(client, entities):
    post_dpp(client, V1_JWT)
    vc = new_vc(dpp_id=DEMO_DPP_ID, validFrom="2026-10-20T00:00:00Z")
    assert_rejected(post_version(client, DEMO_DPP_ID, sign(vc, OTHER_KEY)), "signatureValid")
    assert [v["version"] for v in client.get(f"/v1/dpp/{DEMO_DPP_ID}/versions").json()] == [1]


def test_recycled_dpp_does_not_accept_versions(client, entities):
    post_dpp(client, V1_JWT)
    with entities.begin() as conn:
        conn.execute(text("UPDATE dpps SET status = 'RECYCLED'"))
    assert post_version(client, DEMO_DPP_ID, V2_JWT).status_code == 409


def test_new_version_updates_columns_used_by_the_ml_check(client, entities):
    post_dpp(client, V1_JWT)
    vc = copy.deepcopy(EXAMPLE_VC)
    vc["validFrom"] = "2026-10-20T00:00:00Z"
    vc["credentialSubject"]["characteristics"]["packagingType"] = "GLASS_BOTTLE"
    assert post_version(client, DEMO_DPP_ID, sign(vc)).status_code == 201
    with entities.connect() as conn:
        assert conn.execute(text("SELECT packaging_type FROM dpps")).scalar_one() == "GLASS_BOTTLE"


def test_concurrent_versions_never_go_backwards(client, entities):
    """Muchas versiones a la vez: el validFrom de la historia tiene que ir siempre creciendo."""
    post_dpp(client, V1_JWT)
    jwts = [sign(new_vc(dpp_id=DEMO_DPP_ID, validFrom=f"2026-10-{day}T00:00:00Z")) for day in range(28, 15, -1)]
    with ThreadPoolExecutor(len(jwts)) as pool:
        statuses = list(pool.map(lambda jwt: post_version(client, DEMO_DPP_ID, jwt).status_code, jwts))
    assert set(statuses) <= {201, 400}, statuses
    history = client.get(f"/v1/dpp/{DEMO_DPP_ID}/versions").json()
    assert [v["version"] for v in history] == list(range(1, len(history) + 1))
    dates = [v["validFrom"] for v in history]
    assert dates == sorted(set(dates))
    assert sum(v["supersededAt"] is None for v in history) == 1


# --- GET /dpp (listado) -----------------------------------------------------------------------

def register_many(client, count, did=DEMO_DID, key=DEMO_KEY, headers=MANUFACTURER):
    return [post_dpp(client, sign(new_vc(did=did), key, did), headers).json()["dppId"] for _ in range(count)]


def test_list_requires_an_entity_or_admin(client, entities):
    assert client.get("/v1/dpp").status_code == 401
    assert client.get("/v1/dpp", headers=CITIZEN).status_code == 403


def test_pure_manufacturer_only_sees_its_own(client, entities):
    mine = register_many(client, 2)
    theirs = register_many(client, 1, OTHER_DID, OTHER_KEY, OTHER_MANUFACTURER)
    assert {d["dppId"] for d in client.get("/v1/dpp", headers=MANUFACTURER).json()["items"]} == set(mine)
    assert {d["dppId"] for d in client.get("/v1/dpp", headers=OTHER_MANUFACTURER).json()["items"]} == set(theirs)


@pytest.mark.parametrize("headers", [ADMIN, LOGISTICS, POINT, auth(["RETAILER"], OTHER_ID),
                                     auth(["MANUFACTURER", "LOGISTICS"], DEMO_ID)])
def test_other_roles_see_all(client, entities, headers):
    expected = set(register_many(client, 1)) | set(register_many(client, 1, OTHER_DID, OTHER_KEY, OTHER_MANUFACTURER))
    assert {d["dppId"] for d in client.get("/v1/dpp", headers=headers).json()["items"]} == expected


def test_list_filters(client, entities):
    first = register_many(client, 1)[0]
    vc = new_vc()
    vc["credentialSubject"]["batchNumber"] = "OTRO-LOTE"
    second = post_dpp(client, sign(vc)).json()["dppId"]
    with entities.begin() as conn:
        conn.execute(text("UPDATE dpps SET status = 'SOLD' WHERE dpp_id = CAST(:id AS uuid)"), {"id": first})

    items = client.get("/v1/dpp", headers=ADMIN, params={"batchNumber": "OTRO-LOTE"}).json()["items"]
    assert [d["dppId"] for d in items] == [second]
    items = client.get("/v1/dpp", headers=ADMIN, params={"status": "SOLD"}).json()["items"]
    assert [d["dppId"] for d in items] == [first]


def test_list_pagination_visits_each_dpp_once(client, entities):
    expected = register_many(client, 5)
    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        body = client.get("/v1/dpp", headers=ADMIN, params=params).json()
        seen += [d["dppId"] for d in body["items"]]
        cursor, pages = body["nextCursor"], pages + 1
        if cursor is None:
            break
    assert pages == 3 and len(seen) == 5 and set(seen) == set(expected)


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"status": "ROTO"}, {"cursor": "no-es-un-cursor"},
    {"cursor": "W10="}, {"batchNumber": "a\x00b"}, {"batchNumber": "x" * 65},
])
def test_list_invalid_params_422(client, entities, params):
    assert client.get("/v1/dpp", headers=ADMIN, params=params).status_code == 422


def test_list_shows_only_the_current_version(client, entities):
    post_dpp(client, V1_JWT)
    post_version(client, DEMO_DPP_ID, V2_JWT)
    items = client.get("/v1/dpp", headers=ADMIN).json()["items"]
    assert len(items) == 1 and items[0]["version"] == 2


# --- POST /dpp/{id}/verify --------------------------------------------------------------------

def verify(client, dpp_id=DEMO_DPP_ID, headers=POINT):
    return client.post(f"/v1/dpp/{dpp_id}/verify", headers=headers)


@pytest.mark.parametrize("headers", [POINT, ADMIN])
def test_verify_ok(client, entities, headers):
    post_dpp(client, V1_JWT)
    r = verify(client, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["valid"] is True and body["dppId"] == DEMO_DPP_ID and body["errors"] == []
    checks = body["checks"]
    assert checks.pop("notRevoked") is None and checks.pop("onChainAnchorMatches") is None
    assert all(value is True for value in checks.values()) and len(checks) == 8


def test_verify_permissions(client, entities):
    post_dpp(client, V1_JWT)
    assert client.post(f"/v1/dpp/{DEMO_DPP_ID}/verify").status_code == 401
    for headers in (CITIZEN, MANUFACTURER, LOGISTICS):
        assert verify(client, headers=headers).status_code == 403
    assert verify(client, uuid4()).status_code == 404


def test_verify_detects_inactive_manufacturer(client, entities):
    post_dpp(client, V1_JWT)
    with entities.begin() as conn:
        conn.execute(text("UPDATE entities SET active = FALSE WHERE entity_id = CAST(:id AS uuid)"), {"id": DEMO_ID})
    r = verify(client)
    assert r.status_code == 200  # un resultado negativo no es un error HTTP
    assert r.json()["valid"] is False and r.json()["checks"]["manufacturerActive"] is False
    assert r.json()["checks"]["signatureValid"] is True


def test_verify_detects_key_replaced_in_db(client, entities):
    """Si alguien cambia la clave pública en la BD, las firmas dejan de cuadrar."""
    post_dpp(client, V1_JWT)
    with entities.begin() as conn:
        conn.execute(text("UPDATE entities SET public_jwk = CAST(:jwk AS jsonb) WHERE entity_id = CAST(:id AS uuid)"),
                     {"jwk": json.dumps(jwk_of()), "id": DEMO_ID})
    body = verify(client).json()
    assert body["valid"] is False and body["checks"]["signatureValid"] is False and body["errors"]


def test_verify_detects_expired_credential(client, entities, monkeypatch):
    vc = new_vc(validUntil="2999-01-01T00:00:00Z")
    dpp_id = post_dpp(client, sign(vc)).json()["dppId"]
    from datetime import datetime, timezone

    original = dpp_vc.verify_vc_jwt
    monkeypatch.setattr(dpp_vc, "verify_vc_jwt", lambda jwt, resolve, schema, issuer: original(
        jwt, resolve, schema, issuer, now=datetime(3000, 1, 1, tzinfo=timezone.utc)))
    body = verify(client, dpp_id).json()
    assert body["valid"] is False and body["checks"]["withinValidity"] is False
