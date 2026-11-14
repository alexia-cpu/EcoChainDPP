"""Autenticación y perfil (issue 8, PT6). Ver docs/seguridad.md §2."""
from __future__ import annotations

import json
import re
import time

import jwt
import pytest
from sqlalchemy import text

from app import config
from app.security.passwords import hash_password

ANA = {"email": "ana.garcia@example.com", "password": "correct-horse-battery",
       "displayName": "Ana García"}
WALLET = "0x8ba1f109551bd432803012645ac136ddd64dba72"
MANUFACTURER_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"
PUBLIC_JWK = {"kty": "EC", "crv": "secp256k1", "x": "6ok-d5hjiJcmoDdwlWbUI-iuKoqBZimUxN016sVrCwA",
              "y": "75wYqiV2MzL5ATF5tG55vAIDNmRWfixH5DpSB8NLMbw"}


def register(client, **overrides):
    return client.post("/v1/auth/register", json={**ANA, **overrides})


def login(client, email=ANA["email"], password=ANA["password"]):
    return client.post("/v1/auth/login", json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def claims(token):
    return jwt.decode(token, options={"verify_signature": False})


# --- Registro ---------------------------------------------------------------------------------

def test_register_creates_citizen(client, db):
    r = register(client, walletAddress=WALLET.upper().replace("0X", "0x"))
    assert r.status_code == 201
    user = r.json()
    assert user["accountType"] == "CITIZEN" and user["roles"] == ["CITIZEN"]
    assert user["entityId"] is None
    assert user["walletAddress"] == WALLET  # se guarda en minúsculas
    assert "password" not in json.dumps(user).lower()


def test_register_without_wallet_gets_a_generated_one(client, db):
    # Para recibir los ECO del reciclaje: se genera una dirección y no se guarda ninguna clave
    first = register(client).json()["walletAddress"]
    second = register(client, email="otro@example.com").json()["walletAddress"]
    assert re.fullmatch(r"0x[0-9a-f]{40}", first) and re.fullmatch(r"0x[0-9a-f]{40}", second)
    assert first != second
    with db.connect() as conn:
        columns = conn.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'")).scalars().all()
    assert not any("key" in c or "secret" in c for c in columns)


def test_citizen_can_replace_the_generated_wallet_with_their_own(client, db):
    register(client)
    h = bearer(login(client).json()["accessToken"])
    r = client.patch("/v1/users/me", headers=h, json={"walletAddress": WALLET})
    assert r.status_code == 200 and r.json()["walletAddress"] == WALLET


def test_password_stored_as_argon2id(client, db):
    register(client)
    with db.connect() as conn:
        stored = conn.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored.startswith("$argon2id$") and ANA["password"] not in stored


def test_register_duplicate_email_409(client, db):
    assert register(client).status_code == 201
    r = register(client, email="ANA.GARCIA@example.com")  # mismo email, otras mayúsculas
    assert r.status_code == 409
    assert r.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize("body", [
    {**ANA, "password": "corta"},                         # < 10 caracteres
    {**ANA, "email": "no-es-un-email"},
    {**ANA, "walletAddress": "0x123"},
    {**ANA, "accountType": "ADMIN"},                      # campo extra: no se puede escalar
    {**ANA, "roles": ["ADMIN"]},
])
def test_register_invalid_422(client, db, body):
    r = client.post("/v1/auth/register", json=body)
    assert r.status_code == 422
    assert r.headers["content-type"] == "application/problem+json"
    assert "correct-horse" not in r.text  # nunca se devuelve lo recibido


# --- Login ------------------------------------------------------------------------------------

def test_login_returns_token_pair(client, db):
    user_id = register(client).json()["userId"]
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["tokenType"] == "Bearer" and body["expiresIn"] == 900
    c = claims(body["accessToken"])
    assert c["sub"] == user_id and c["roles"] == ["CITIZEN"] and c["entityId"] is None
    assert c["exp"] - c["iat"] == 900 and c["jti"]
    jwt.decode(body["accessToken"], config.JWT_SECRET, algorithms=["HS256"],
               issuer=config.JWT_ISSUER)


def test_login_wrong_password_and_unknown_email_same_401(client, db):
    register(client)
    wrong = login(client, password="otra-contraseña-larga")
    unknown = login(client, email="nadie@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no revela si el email existe


def test_login_rate_limit_429(client, db):
    register(client)
    for _ in range(config.LOGIN_RATE_LIMIT):
        assert login(client, password="otra-contraseña-larga").status_code == 401
    r = login(client)  # incluso con la contraseña buena
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1


# --- Refresh ----------------------------------------------------------------------------------

def test_refresh_rotates_token(client, db):
    register(client)
    first = login(client).json()
    r = client.post("/v1/auth/refresh", json={"refreshToken": first["refreshToken"]})
    assert r.status_code == 200
    second = r.json()
    assert second["refreshToken"] != first["refreshToken"]
    assert client.get("/v1/users/me", headers=bearer(second["accessToken"])).status_code == 200


def test_refresh_reuse_revokes_all_sessions(client, db):
    register(client)
    stolen = login(client).json()["refreshToken"]
    other_session = login(client).json()["refreshToken"]
    new = client.post("/v1/auth/refresh", json={"refreshToken": stolen}).json()["refreshToken"]

    # Alguien reutiliza el token ya rotado → se cierran TODAS las sesiones del usuario
    assert client.post("/v1/auth/refresh", json={"refreshToken": stolen}).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refreshToken": new}).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refreshToken": other_session}).status_code == 401


def test_refresh_only_hash_stored(client, db):
    register(client)
    token = login(client).json()["refreshToken"]
    with db.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM refresh_tokens")).scalar_one()
    assert stored != token and len(stored) == 64


def test_refresh_expired_or_unknown_401(client, db):
    register(client)
    token = login(client).json()["refreshToken"]
    with db.begin() as conn:
        conn.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '1 second'"))
    assert client.post("/v1/auth/refresh", json={"refreshToken": token}).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refreshToken": "inventado"}).status_code == 401


# --- Access token -----------------------------------------------------------------------------

def forge(**overrides):
    now = int(time.time())
    c = {"iss": config.JWT_ISSUER, "sub": "22222222-2222-4222-8222-222222222222",
         "roles": ["ADMIN"], "iat": now, "exp": now + 900, "jti": "x", **overrides}
    return c


@pytest.mark.parametrize("token", [
    None,
    "no-es-un-jwt",
    jwt.encode(forge(), "otro-secreto-de-al-menos-32-caracteres!!", algorithm="HS256"),
    jwt.encode(forge(exp=int(time.time()) - 10), config.JWT_SECRET, algorithm="HS256"),
    jwt.encode(forge(iss="https://otro"), config.JWT_SECRET, algorithm="HS256"),
    jwt.encode(forge(), None, algorithm="none"),  # ataque alg=none
])
def test_invalid_access_token_401(client, db, token):
    headers = bearer(token) if token else {}
    r = client.get("/v1/users/me", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


# --- Perfil -----------------------------------------------------------------------------------

def test_get_and_update_me(client, db):
    register(client)
    h = bearer(login(client).json()["accessToken"])
    assert client.get("/v1/users/me", headers=h).json()["email"] == ANA["email"]

    r = client.patch("/v1/users/me", headers=h, json={"walletAddress": WALLET})
    assert r.status_code == 200 and r.json()["walletAddress"] == WALLET
    assert r.json()["displayName"] == ANA["displayName"]  # lo no enviado no cambia


@pytest.mark.parametrize("body", [
    {"displayName": None}, {"walletAddress": "nope"}, {"roles": ["ADMIN"]}, {"email": "x@y.z"},
])
def test_update_me_invalid_422(client, db, body):
    register(client)
    h = bearer(login(client).json()["accessToken"])
    assert client.patch("/v1/users/me", headers=h, json=body).status_code == 422


def test_entity_user_gets_entity_roles(client, db):
    with db.begin() as conn:
        conn.execute(text("""
            INSERT INTO entities (entity_id, name, roles, did, public_jwk, eth_address)
            VALUES (CAST(:id AS uuid), 'Fabricante Demo S.L.', '{MANUFACTURER,LOGISTICS}',
                    'did:web:api.ecochain.local:v1:entities:' || :id, CAST(:jwk AS jsonb),
                    '0xa17e753211146559fd95a0243107563c6b3a66e1')
        """), {"id": MANUFACTURER_ID, "jwk": json.dumps(PUBLIC_JWK)})
        conn.execute(text("""
            INSERT INTO users (email, password_hash, display_name, account_type, entity_id)
            VALUES ('fabrica@example.com', :hash, 'Fábrica', 'ENTITY', CAST(:id AS uuid))
        """), {"id": MANUFACTURER_ID, "hash": hash_password("contraseña-de-fabrica")})
    token = login(client, "fabrica@example.com", "contraseña-de-fabrica").json()["accessToken"]
    c = claims(token)
    assert c["roles"] == ["MANUFACTURER", "LOGISTICS"] and c["entityId"] == MANUFACTURER_ID
    me = client.get("/v1/users/me", headers=bearer(token)).json()
    assert me["accountType"] == "ENTITY" and me["entityId"] == MANUFACTURER_ID


# --- Autorización por rol (dependencia que usarán los siguientes endpoints) --------------------

def test_require_roles():
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient

    from app import errors
    from app.security.deps import require_roles
    from app.security.tokens import create_access_token

    mini = FastAPI()
    errors.install(mini)

    @mini.get("/solo-fabricante")
    def _(user=Depends(require_roles("MANUFACTURER"))):
        return {"ok": True}

    c = TestClient(mini)
    multi = create_access_token("u1", ["MANUFACTURER", "LOGISTICS"], MANUFACTURER_ID)
    citizen = create_access_token("u2", ["CITIZEN"], None)
    assert c.get("/solo-fabricante", headers=bearer(multi)).status_code == 200
    assert c.get("/solo-fabricante", headers=bearer(citizen)).status_code == 403
    assert c.get("/solo-fabricante").status_code == 401
