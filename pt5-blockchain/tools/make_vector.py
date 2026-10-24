"""Generate Hardhat test vectors from the repository's signed JWT examples."""

import base64
import hashlib
import json
import os
from pathlib import Path

from eth_keys import keys
from eth_utils import keccak


REPO = Path(os.environ.get("ECOCHAIN_REPO", Path(__file__).resolve().parents[2])).expanduser()
EXAMPLES = REPO / "pt2-dpp-api" / "examples"
OUTPUT = Path(__file__).resolve().parents[1] / "test-vectors" / "vectors.json"
DID = json.loads(
    (EXAMPLES / "demo-keys" / "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5.did.json").read_text()
)
ISSUER = DID["alsoKnownAs"][0].split(":")[-1]


def decode_base64url(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hex_bytes(value: bytes) -> str:
    return "0x" + value.hex()


def make_vector(jwt_file: str) -> dict:
    jwt = (EXAMPLES / jwt_file).read_text().strip()
    header, payload, encoded_signature = jwt.split(".")
    signing_hash = hashlib.sha256(f"{header}.{payload}".encode()).digest()
    signature = decode_base64url(encoded_signature)
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")

    for recovery_id in (0, 1):
        public_key = keys.Signature(vrs=(recovery_id, r, s)).recover_public_key_from_msg_hash(
            signing_hash
        )
        if public_key.to_checksum_address() == ISSUER:
            v = recovery_id + 27
            break
    else:
        raise SystemExit("ningun v recupera al emisor esperado")

    product_id = json.loads(decode_base64url(payload))["credentialSubject"]["id"]
    return {
        "productId": product_id,
        "dppKey": hex_bytes(keccak(text=product_id)),
        "credentialDigest": hex_bytes(hashlib.sha256(jwt.encode()).digest()),
        "signingHash": hex_bytes(signing_hash),
        "v": v,
        "r": hex_bytes(signature[:32]),
        "s": hex_bytes(signature[32:]),
    }


vectors = {
    "issuer": ISSUER,
    "v1": make_vector("dpp-example.vc.jwt"),
    "v2": make_vector("dpp-example.v2.vc.jwt"),
}
OUTPUT.parent.mkdir(exist_ok=True)
OUTPUT.write_text(json.dumps(vectors, indent=2) + "\n")
print(json.dumps(vectors, indent=2))