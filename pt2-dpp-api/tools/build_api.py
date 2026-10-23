#!/usr/bin/env python3
"""
Genera dist/openapi.bundled.yaml: la especificación de la API en UN SOLO FICHERO, con ejemplos.

Es el fichero que usa el resto del equipo:
  - Swagger Editor (https://editor.swagger.io) → abrir y listo, sin ficheros externos.
  - Prism (mock)                              → devuelve estos ejemplos.
  - openapi-generator (cliente web, PT4)     → no tiene que resolver $ref externos.

Pasos:
  1. Empaqueta api/openapi.yaml + schemas/ (DPP y DTE) con Redocly (npx @redocly/cli).
  2. Añade ejemplos coherentes entre sí, construidos a partir de examples/ (DPP y DTE firmados reales).
  3. Valida la especificación resultante y cada ejemplo contra su esquema.

Uso:  python3 tools/build_api.py          (requiere Node.js/npx y: pip install pyyaml jsonschema openapi-spec-validator)
Ejecutarlo cada vez que cambie api/openapi.yaml, schemas/ o examples/.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "api" / "openapi.yaml", ROOT / "dist" / "openapi.bundled.yaml"
EX = ROOT / "examples"

# --- IDs de ejemplo (coherentes en toda la especificación) ---
E = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"      # fabricante
P = "11111111-1111-4111-8111-111111111111"      # punto limpio
C = "22222222-2222-4222-8222-222222222222"      # ciudadana
S = "33333333-3333-4333-8333-333333333333"      # sesión de reciclaje
D_OK = "44444444-4444-4444-8444-444444444444"   # depósito aceptado
D_KO = "55555555-5555-4555-8555-555555555555"   # depósito rechazado
EV = "9a7b1c2d-3e4f-4a5b-8c6d-7e8f9a0b1c2d"     # evento SHIPPED
RV = "66666666-6666-4666-8666-666666666666"     # evento RECYCLED
ITEM = "6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12"
PRODUCT_ID = f"https://id.ecochain.local/dpp/{ITEM}"
WALLET = "0x8ba1f109551bd432803012645ac136ddd64dba72"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def demo_access_token() -> str:
    """JWT HS256 de ejemplo (secreto de demo), solo para que el ejemplo sea realista."""
    h = b64u(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = b64u(json.dumps({"sub": C, "roles": ["CITIZEN"], "iat": 1760425200, "exp": 1760426100,
                         "jti": "7d1f0c9e-0b8a-4e57-9a3f-5c2b1e0d4a66"}, separators=(",", ":")).encode())
    sig = hmac.new(b"demo-secret-no-usar", f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{b64u(sig)}"


def build_examples() -> dict:
    jwt1 = (EX / "dpp-example.vc.jwt").read_text().strip()
    jwt2 = (EX / "dpp-example.v2.vc.jwt").read_text().strip()
    vc1 = json.loads((EX / "dpp-example.vc.json").read_text())
    vc2 = json.loads((EX / "dpp-example.v2.vc.json").read_text())
    did = json.loads((EX / "demo-keys" / f"{E}.did.json").read_text())
    platform_did = json.loads((EX / "demo-keys" / "platform.did.json").read_text())
    dte_ship = (EX / "dte-shipped-example.vc.jwt").read_text().strip()
    dte_rec = (EX / "dte-recycled-example.vc.jwt").read_text().strip()
    ship_vc = json.loads((EX / "dte-shipped-example.vc.json").read_text())
    rec_vc = json.loads((EX / "dte-recycled-example.vc.json").read_text())
    d1 = "0x" + hashlib.sha256(jwt1.encode()).hexdigest()
    d2 = "0x" + hashlib.sha256(jwt2.encode()).hexdigest()
    eth = did["alsoKnownAs"][0].split(":")[-1]
    anchor1, anchor2 = "0x" + "1a" * 32, "0x" + "2b" * 32

    entity = {"entityId": E, "name": "Fabricante Demo S.L.", "roles": ["MANUFACTURER", "LOGISTICS"],
              "registeredId": "B00000000", "did": did["id"], "ethAddress": eth,
              "location": "Barcelona", "active": True, "createdAt": "2026-10-12T09:00:00Z"}
    rec_v1 = {"dppId": ITEM, "productId": PRODUCT_ID, "version": 1, "credential": jwt1,
              "credentialDigest": d1, "decoded": vc1, "status": "MANUFACTURED",
              "anchorTxHash": None, "createdAt": "2026-10-13T10:00:05Z", "updatedAt": "2026-10-13T10:00:05Z"}
    rec_v2 = {**rec_v1, "version": 2, "credential": jwt2, "credentialDigest": d2, "decoded": vc2,
              "status": "IN_TRANSIT", "anchorTxHash": anchor2, "updatedAt": "2026-10-14T07:00:05Z"}
    classification_ok = {"materialCategory": "plastic", "confidence": 0.93, "modelVersion": "yolo-ecochain-0.1"}
    classification_ko = {"materialCategory": "metal", "confidence": 0.88, "modelVersion": "yolo-ecochain-0.1"}
    deposit_ok = {"depositId": D_OK, "productId": PRODUCT_ID, "dppId": ITEM, "citizenId": C, "pointId": P,
                  "result": "ACCEPTED", "reasons": [], "classification": classification_ok,
                  "reward": {"status": "PENDING", "amount": "10", "txHash": None},
                  "createdAt": "2026-10-14T18:30:12Z"}
    deposit_ko = {"depositId": D_KO, "productId": PRODUCT_ID, "dppId": ITEM, "citizenId": C, "pointId": P,
                  "result": "REJECTED", "reasons": ["TYPE_MISMATCH"], "classification": classification_ko,
                  "reward": None, "createdAt": "2026-10-14T18:29:40Z"}
    event = {"eventId": EV, "dppId": ITEM, "type": "SHIPPED", "actorEntityId": E, "issuerDid": did["id"],
             "previousStatus": "MANUFACTURED", "newStatus": "IN_TRANSIT", "credential": dte_ship,
             "credentialDigest": "0x" + hashlib.sha256(dte_ship.encode()).hexdigest(),
             "epcisEvent": ship_vc["credentialSubject"][0], "recordedAt": "2026-10-14T06:30:02Z", "txHash": None}
    event_rec = {"eventId": RV, "dppId": ITEM, "type": "RECYCLED", "actorEntityId": P, "issuerDid": platform_did["id"],
                 "previousStatus": "IN_TRANSIT", "newStatus": "RECYCLED", "credential": dte_rec,
                 "credentialDigest": "0x" + hashlib.sha256(dte_rec.encode()).hexdigest(),
                 "epcisEvent": rec_vc["credentialSubject"][0], "recordedAt": "2026-10-14T18:30:12Z", "txHash": None}
    citizen = {"userId": C, "email": "ana.garcia@example.com", "displayName": "Ana García",
               "accountType": "CITIZEN", "roles": ["CITIZEN"], "entityId": None, "walletAddress": WALLET, "tokenBalance": "30"}
    tokens = {"accessToken": demo_access_token(), "refreshToken": "rt_5mY8pQ2vK9xW3nB7cL1dF6hJ4tR0sA",
              "expiresIn": 900, "tokenType": "Bearer"}
    checks_ok = {"headerValid": True, "didResolved": True, "signatureValid": True, "schemaValid": True,
                 "issuerIsManufacturer": True, "massFractionsSumToOne": True, "withinValidity": True,
                 "manufacturerActive": True, "notRevoked": None, "onChainAnchorMatches": True}

    def problem(status, title, detail):
        return {"type": "about:blank", "title": title, "status": status, "detail": detail}

    return {
        # --- peticiones ---
        "RegisterRequest": {"email": "ana.garcia@example.com", "password": "correct-horse-battery", "displayName": "Ana García"},
        "LoginRequest": {"email": "ana.garcia@example.com", "password": "correct-horse-battery"},
        "RefreshRequest": {"refreshToken": tokens["refreshToken"]},
        "PatchMeRequest": {"walletAddress": WALLET},
        "EntityUpdateRequest": {"roles": ["MANUFACTURER", "LOGISTICS"]},
        "EntityCreateRequest": {"name": entity["name"], "roles": ["MANUFACTURER", "LOGISTICS"], "registeredId": "B00000000",
                                "publicKeyJwk": did["verificationMethod"][0]["publicKeyJwk"], "location": "Barcelona"},
        "DppV1Jwt": jwt1,
        "DppV2Jwt": jwt2,
        "DteShippedJwt": dte_ship,
        "SessionCreateRequest": {"pointId": P},
        "DepositCreateRequest": {"sessionId": S, "productId": PRODUCT_ID, "classification": classification_ok},
        "DepositCreateMismatch": {"sessionId": S, "productId": PRODUCT_ID, "classification": classification_ko},
        # --- respuestas ---
        "Citizen": citizen,
        "Tokens": tokens,
        "DepositsPage": {"items": [{**deposit_ok, "reward": {"status": "CONFIRMED", "amount": "10", "txHash": "0x" + "3c" * 32}}],
                         "nextCursor": None},
        "Entity": entity,
        "DidDocument": did,
        "PlatformDidDocument": platform_did,
        "DppRecordV1": rec_v1,
        "DppRecordV2": rec_v2,
        "DppPage": {"items": [rec_v2], "nextCursor": None},
        "DppVersions": [
            {"version": 1, "credentialDigest": d1, "validFrom": vc1["validFrom"], "createdAt": rec_v1["createdAt"],
             "supersededAt": "2026-10-14T07:00:05Z", "anchorTxHash": anchor1},
            {"version": 2, "credentialDigest": d2, "validFrom": vc2["validFrom"], "createdAt": "2026-10-14T07:00:05Z",
             "supersededAt": None, "anchorTxHash": anchor2}],
        "VerificationValid": {"dppId": ITEM, "valid": True, "checks": checks_ok, "errors": []},
        "VerificationTampered": {"dppId": ITEM, "valid": False,
                                 "checks": {**checks_ok, "signatureValid": False, "onChainAnchorMatches": False},
                                 "errors": ["firma inválida (la credencial ha sido modificada o no la firmó esta clave)"]},
        "Events": [event, event_rec],
        "Event": event,
        "Session": {"sessionId": S, "pointId": P, "expiresAt": "2026-10-14T18:35:00Z"},
        "DepositAccepted": deposit_ok,
        "DepositRejected": deposit_ko,
        # --- errores ---
        "Problem401": problem(401, "Unauthorized", "Falta el token o ha caducado"),
        "Problem403": problem(403, "Forbidden", "Tu rol no permite esta operación"),
        "Problem404": problem(404, "Not Found", "El recurso no existe"),
        "Problem409": problem(409, "Conflict", "Transición de estado no permitida: IN_TRANSIT → SOLD"),
        "Problem422": problem(422, "Unprocessable Content", "El cuerpo no cumple el esquema"),
        "Problem429": problem(429, "Too Many Requests", "Demasiados intentos, espera un minuto"),
        "Problem400Credential": problem(400, "Credencial inválida", "signatureValid=false: la credencial ha sido modificada"),
        "Problem400Event": problem(400, "Evento inválido", "issuerIsActor=false: el emisor del evento no es tu entidad"),
    }


# (ruta, método, código|"request", media type) → {nombre del ejemplo: clave en build_examples()}
# El PRIMERO de cada entrada es el que Prism devuelve por defecto.
WIRING = {
    ("/auth/register", "post", "request", "application/json"): {"default": "RegisterRequest"},
    ("/auth/register", "post", "201", "application/json"): {"default": "Citizen"},
    ("/auth/login", "post", "request", "application/json"): {"default": "LoginRequest"},
    ("/auth/login", "post", "200", "application/json"): {"default": "Tokens"},
    ("/auth/refresh", "post", "request", "application/json"): {"default": "RefreshRequest"},
    ("/auth/refresh", "post", "200", "application/json"): {"default": "Tokens"},
    ("/users/me", "get", "200", "application/json"): {"default": "Citizen"},
    ("/users/me", "patch", "request", "application/json"): {"default": "PatchMeRequest"},
    ("/users/me", "patch", "200", "application/json"): {"default": "Citizen"},
    ("/users/me/deposits", "get", "200", "application/json"): {"default": "DepositsPage"},
    ("/entities", "post", "request", "application/json"): {"default": "EntityCreateRequest"},
    ("/entities", "post", "201", "application/json"): {"default": "Entity"},
    ("/entities/{entityId}", "get", "200", "application/json"): {"default": "Entity"},
    ("/entities/{entityId}", "patch", "request", "application/json"): {"default": "EntityUpdateRequest"},
    ("/entities/{entityId}", "patch", "200", "application/json"): {"default": "Entity"},
    ("/platform/did.json", "get", "200", "application/did+json"): {"default": "PlatformDidDocument"},
    ("/entities/{entityId}/did.json", "get", "200", "application/did+json"): {"default": "DidDocument"},
    ("/dpp", "post", "request", "application/vc+jwt"): {"v1": "DppV1Jwt"},
    ("/dpp", "post", "201", "application/json"): {"default": "DppRecordV1"},
    ("/dpp", "post", "400", "application/problem+json"): {"default": "Problem400Credential"},
    ("/dpp", "get", "200", "application/json"): {"default": "DppPage"},
    ("/dpp/{dppId}", "get", "200", "application/json"): {"default": "DppRecordV2"},
    ("/dpp/{dppId}", "get", "200", "application/vc+jwt"): {"v2": "DppV2Jwt"},
    ("/dpp/{dppId}/versions", "post", "request", "application/vc+jwt"): {"v2": "DppV2Jwt"},
    ("/dpp/{dppId}/versions", "post", "201", "application/json"): {"default": "DppRecordV2"},
    ("/dpp/{dppId}/versions", "post", "400", "application/problem+json"): {"default": "Problem400Credential"},
    ("/dpp/{dppId}/versions", "get", "200", "application/json"): {"default": "DppVersions"},
    ("/dpp/{dppId}/versions/{version}", "get", "200", "application/vc+jwt"): {"v1": "DppV1Jwt", "v2": "DppV2Jwt"},
    ("/dpp/{dppId}/verify", "post", "200", "application/json"): {"valid": "VerificationValid", "tampered": "VerificationTampered"},
    ("/dpp/{dppId}/events", "get", "200", "application/json"): {"default": "Events"},
    ("/dpp/{dppId}/events", "post", "request", "application/vc+jwt"): {"shipped": "DteShippedJwt"},
    ("/dpp/{dppId}/events", "post", "400", "application/problem+json"): {"default": "Problem400Event"},
    ("/dpp/{dppId}/events", "post", "201", "application/json"): {"default": "Event"},
    ("/recycling/sessions", "post", "request", "application/json"): {"default": "SessionCreateRequest"},
    ("/recycling/sessions", "post", "201", "application/json"): {"default": "Session"},
    ("/recycling/deposits", "post", "request", "application/json"): {"accepted": "DepositCreateRequest", "mismatch": "DepositCreateMismatch"},
    ("/recycling/deposits", "post", "201", "application/json"): {"accepted": "DepositAccepted", "rejected": "DepositRejected"},
    ("/recycling/deposits/{depositId}", "get", "200", "application/json"): {"default": "DepositAccepted"},
}
RESPONSE_WIRING = {  # components/responses → ejemplo de error
    "Unauthorized": "Problem401", "Forbidden": "Problem403", "NotFound": "Problem404",
    "Conflict": "Problem409", "ValidationError": "Problem422", "TooManyRequests": "Problem429",
}


def bundle() -> dict:
    npx = shutil.which("npx")
    if not npx:
        sys.exit("Falta Node.js (npx) para empaquetar con Redocly")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "bundled.yaml"
        subprocess.run([npx, "--yes", "@redocly/cli@1", "bundle", str(SRC), "-o", str(out)],
                       check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
        return yaml.safe_load(out.read_text(encoding="utf-8"))


def schema_at(doc: dict, path, method, code, media):
    op = doc["paths"][path][method]
    if code == "request":
        target = op["requestBody"]["content"][media]
    else:
        resp = op["responses"][code]
        if "$ref" in resp:
            resp = doc["components"]["responses"][resp["$ref"].split("/")[-1]]
        target = resp["content"][media]
    return target


def validate_example(doc: dict, schema: dict, value, label: str) -> list[str]:
    from jsonschema import Draft202012Validator, FormatChecker
    root = {"$schema": "https://json-schema.org/draft/2020-12/schema", "components": doc["components"], **schema}
    errs = list(Draft202012Validator(root, format_checker=FormatChecker()).iter_errors(value))
    return [f"{label}: /{'/'.join(map(str, e.absolute_path))}: {e.message[:160]}" for e in errs[:5]]


def main() -> int:
    doc = bundle()
    ex = build_examples()
    doc.setdefault("components", {})["examples"] = {
        k: {"summary": k, "value": v} for k, v in ex.items()}
    doc["servers"].append({"url": "http://localhost:4010", "description": "Mock Prism (las rutas van sin /v1)"})

    errors = []
    for (path, method, code, media), names in WIRING.items():
        target = schema_at(doc, path, method, code, media)
        target["examples"] = {n: {"$ref": f"#/components/examples/{k}"} for n, k in names.items()}
        for n, k in names.items():
            errors += validate_example(doc, target["schema"], ex[k], f"{method.upper()} {path} {code} [{n}]")
    for resp, k in RESPONSE_WIRING.items():
        c = doc["components"]["responses"][resp]["content"]["application/problem+json"]
        c["examples"] = {"default": {"$ref": f"#/components/examples/{k}"}}
        errors += validate_example(doc, c["schema"], ex[k], f"response {resp}")

    OUT.parent.mkdir(exist_ok=True)
    header = ("# GENERADO por tools/build_api.py a partir de api/openapi.yaml + schemas/ + examples/.\n"
              "# NO EDITAR A MANO: editar las fuentes y regenerar.\n")
    OUT.write_text(header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")

    from openapi_spec_validator import validate
    validate(yaml.safe_load(OUT.read_text(encoding="utf-8")))
    shutil.copy(ROOT / "api" / "resolver.openapi.yaml", OUT.parent / "resolver.openapi.yaml")

    ops = sum(1 for p in doc["paths"].values() for m in p if m in ("get", "post", "put", "patch", "delete"))
    print(f"OK {OUT.relative_to(ROOT)}: {ops} operaciones, {len(ex)} ejemplos, especificación válida")
    if errors:
        print("Ejemplos que NO cumplen su esquema:", *errors, sep="\n  ")
        return 1
    print("Todos los ejemplos cumplen su esquema")
    return 0


if __name__ == "__main__":
    sys.exit(main())
