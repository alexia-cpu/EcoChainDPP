#!/usr/bin/env python3
"""
Emisión y verificación de DPP como Verifiable Credentials (PT2/PT6 de EcoChain).

Alineado con UNTP (https://untp.unece.org/docs/specification/VerifiableCredentials):
  - VCDM 2.0 asegurada con prueba envolvente JOSE  → media type application/vc+jwt
  - Algoritmo ES256K (ECDSA secp256k1 + SHA-256, RFC 8812): la misma curva que Ethereum,
    así PT5 puede comprobar la firma on-chain con ecrecover.
  - Emisor identificado con did:web (UNTP: MUST implementar did:web). EcoChain aloja
    un DID por entidad: did:web:api.ecochain.local:v1:entities:{entityId}
  - El JWT se guarda y se distribuye TAL CUAL (UNTP: re-serializar invalida la prueba).

Uso:
  python3 dpp_vc.py keygen --entity-id <uuid> --out-dir ./keys     # clave + did.json
  python3 dpp_vc.py issue  --key keys/<id>.private.jwk --vc dpp.vc.json --out dpp.vc.jwt
  python3 dpp_vc.py verify --jwt dpp.vc.jwt --did-doc keys/<id>.did.json

Dependencias: pip install cryptography jsonschema eth-utils "eth-hash[pycryptodome]"
verify_vc_jwt() está pensada para reutilizarse tal cual en la API.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature
from eth_utils import keccak, to_checksum_address

ALG, TYP, CTY = "ES256K", "vc+jwt", "vc"
DID_HOST, DID_PATH = "api.ecochain.local", ("v1", "entities")
CHAIN_ID = 11155111  # Sepolia (acordar con PT5)
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
DEFAULT_SCHEMA = Path(__file__).resolve().parent.parent / "schemas" / "dpp.schema.json"


# ---------- utilidades ----------
def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _int32(b: bytes) -> int:
    return int.from_bytes(b, "big")


# ---------- claves, JWK y DID ----------
def public_jwk(pub: ec.EllipticCurvePublicKey) -> dict:
    n = pub.public_numbers()
    return {"kty": "EC", "crv": "secp256k1",
            "x": b64u(n.x.to_bytes(32, "big")), "y": b64u(n.y.to_bytes(32, "big"))}


def private_jwk(priv: ec.EllipticCurvePrivateKey) -> dict:
    return {**public_jwk(priv.public_key()),
            "d": b64u(priv.private_numbers().private_value.to_bytes(32, "big"))}


def key_from_jwk(jwk: dict):
    if jwk.get("kty") != "EC" or jwk.get("crv") != "secp256k1":
        raise ValueError("JWK no es EC secp256k1")
    pubnums = ec.EllipticCurvePublicNumbers(_int32(b64u_dec(jwk["x"])), _int32(b64u_dec(jwk["y"])), ec.SECP256K1())
    if "d" in jwk:
        return ec.EllipticCurvePrivateNumbers(_int32(b64u_dec(jwk["d"])), pubnums).private_key()
    return pubnums.public_key()


def eth_address(pub: ec.EllipticCurvePublicKey) -> str:
    raw = pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return to_checksum_address(keccak(raw[1:])[-20:])


def did_for_entity(entity_id: str) -> str:
    return ":".join(["did:web", DID_HOST, *DID_PATH, entity_id])


def did_web_url(did: str) -> str:
    """did:web:host:a:b → https://host/a/b/did.json"""
    parts = did.split(":")[2:]
    return "https://" + "/".join(parts) + ("/did.json" if len(parts) > 1 else "/.well-known/did.json")


def did_document(did: str, pub: ec.EllipticCurvePublicKey) -> dict:
    return {
        "@context": ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/jwk/v1"],
        "id": did,
        "verificationMethod": [
            {"id": f"{did}#key-1", "type": "JsonWebKey", "controller": did, "publicKeyJwk": public_jwk(pub)},
        ],
        "assertionMethod": [f"{did}#key-1"],
        # Misma clave en formato blockchain (CAIP-10) para que PT5 la use con ecrecover
        "alsoKnownAs": [f"eip155:{CHAIN_ID}:{eth_address(pub)}"],
    }


# ---------- emitir ----------
def issue_vc(vc: dict, priv: ec.EllipticCurvePrivateKey, kid: str) -> str:
    header = {"alg": ALG, "typ": TYP, "cty": CTY, "kid": kid}
    signing_input = (b64u(json.dumps(header, separators=(",", ":")).encode()) + "." +
                     b64u(json.dumps(vc, separators=(",", ":"), ensure_ascii=False).encode()))
    r, s = decode_dss_signature(priv.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
    if s > SECP256K1_N // 2:  # low-S: evita maleabilidad y es lo que exige ecrecover
        s = SECP256K1_N - s
    return signing_input + "." + b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def credential_digest(jwt: str) -> str:
    """sha256 del JWT exacto; es lo que se ancla en la blockchain."""
    return "0x" + hashlib.sha256(jwt.encode()).hexdigest()


# ---------- verificar ----------
@dataclass
class Checks:
    headerValid: bool = False
    didResolved: bool = False
    signatureValid: bool = False
    schemaValid: bool = False
    issuerIsManufacturer: bool = False
    massFractionsSumToOne: bool = False
    withinValidity: bool = False

    @property
    def valid(self) -> bool:
        return all(asdict(self).values())


def _parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def verify_vc_jwt(jwt: str, resolve_did: Callable[[str], dict], schema: dict | None = None,
                  expected_issuer: str | None = None, now: datetime | None = None):
    """
    Devuelve (checks, vc_decodificada | None, errores).
    resolve_did(did) -> DID document (en la API: lectura de la tabla entities).
    expected_issuer: DID de la entidad del usuario que sube el DPP (si aplica).
    """
    c, errors, vc = Checks(), [], None
    try:
        h64, p64, s64 = jwt.strip().split(".")
        header, vc = json.loads(b64u_dec(h64)), json.loads(b64u_dec(p64))
        sig = b64u_dec(s64)
    except Exception as exc:
        return c, None, [f"JWT malformado: {exc}"]

    kid = header.get("kid", "")
    issuer = (vc.get("issuer") or {}).get("id") if isinstance(vc.get("issuer"), dict) else vc.get("issuer")
    c.headerValid = (header.get("alg") == ALG and header.get("typ") == TYP
                     and kid.split("#")[0] == issuer and "#" in kid)
    if not c.headerValid:
        errors.append(f"cabecera inválida (alg={header.get('alg')}, typ={header.get('typ')}, kid={kid}, issuer={issuer})")

    pub = None
    try:
        doc = resolve_did(kid.split("#")[0])
        vm = next(m for m in doc["verificationMethod"] if m["id"] == kid)
        if kid not in doc.get("assertionMethod", []):
            raise ValueError("la clave no está autorizada para assertionMethod")
        pub = key_from_jwk(vm["publicKeyJwk"])
        c.didResolved = True
    except Exception as exc:
        errors.append(f"DID/clave no resuelta: {exc!r}")

    if pub is not None and len(sig) == 64:
        r, s = _int32(sig[:32]), _int32(sig[32:])
        try:
            pub.verify(encode_dss_signature(r, s), f"{h64}.{p64}".encode(), ec.ECDSA(hashes.SHA256()))
            c.signatureValid = True
        except InvalidSignature:
            errors.append("firma inválida (la credencial ha sido modificada o no la firmó esta clave)")
    elif pub is not None:
        errors.append("la firma no tiene 64 bytes (r||s)")

    if schema is not None:
        from jsonschema import Draft202012Validator, FormatChecker
        errs = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(vc))
        errors += [f"schema: /{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in errs[:20]]
        c.schemaValid = not errs
    else:
        c.schemaValid = True

    subj = vc.get("credentialSubject", {})
    makers = {p.get("party", {}).get("id") for p in subj.get("relatedParty", []) if p.get("role") == "manufacturer"}
    c.issuerIsManufacturer = issuer in makers and (expected_issuer is None or expected_issuer == issuer)
    if not c.issuerIsManufacturer:
        errors.append("el emisor no es el fabricante declarado (o no es la entidad que sube el DPP)")

    fractions = [m.get("massFraction", 0) for m in subj.get("packaging", {}).get("materialUsed", [])]
    c.massFractionsSumToOne = bool(fractions) and abs(sum(fractions) - 1) < 1e-6
    if not c.massFractionsSumToOne:
        errors.append(f"packaging.materialUsed: massFraction suma {sum(fractions)}, no 1")

    now = now or datetime.now(timezone.utc)
    try:
        c.withinValidity = _parse_dt(vc["validFrom"]) <= now and (
            "validUntil" not in vc or now < _parse_dt(vc["validUntil"]))
    except Exception:
        pass
    if not c.withinValidity:
        errors.append("credencial fuera de su periodo de validez")

    return c, vc, errors


# ---------- CLI ----------
def _load(p: str) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _dump(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen"); k.add_argument("--entity-id", required=True); k.add_argument("--out-dir", default=".")
    i = sub.add_parser("issue"); i.add_argument("--key", required=True); i.add_argument("--vc", required=True); i.add_argument("--out", required=True)
    v = sub.add_parser("verify"); v.add_argument("--jwt", required=True)
    v.add_argument("--did-doc", action="append", required=True, help="DID document(s) locales para resolver offline")
    v.add_argument("--schema", default=str(DEFAULT_SCHEMA))
    a = ap.parse_args()

    if a.cmd == "keygen":
        priv, did = ec.generate_private_key(ec.SECP256K1()), did_for_entity(a.entity_id)
        out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
        _dump(out / f"{a.entity_id}.private.jwk", {**private_jwk(priv), "kid": f"{did}#key-1"})
        _dump(out / f"{a.entity_id}.did.json", did_document(did, priv.public_key()))
        print(f"DID: {did}\nPublicado en: {did_web_url(did)}\nDirección Ethereum: {eth_address(priv.public_key())}")
        return 0

    if a.cmd == "issue":
        jwk = _load(a.key)
        jwt = issue_vc(_load(a.vc), key_from_jwk(jwk), jwk["kid"])
        Path(a.out).write_text(jwt, encoding="utf-8")
        print(f"Emitida ({len(jwt)} bytes)\ncredentialDigest {credential_digest(jwt)}")
        return 0

    docs = {d["id"]: d for d in map(_load, a.did_doc)}
    jwt = Path(a.jwt).read_text(encoding="utf-8")
    checks, _, errors = verify_vc_jwt(jwt, lambda did: docs[did], _load(a.schema))
    print(json.dumps({"valid": checks.valid, "checks": asdict(checks),
                      "credentialDigest": credential_digest(jwt), "errors": errors}, indent=2, ensure_ascii=False))
    return 0 if checks.valid else 1


if __name__ == "__main__":
    sys.exit(main())
