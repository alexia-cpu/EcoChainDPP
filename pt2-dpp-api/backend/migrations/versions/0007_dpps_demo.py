"""DPP de la demo: 12 envases de Hacendado ya firmados, para probar el reciclaje sin preparar nada

Sin ningún DPP en la BD, cualquier QR que lea el punto limpio da DPP_NOT_FOUND. Aquí se cargan 2
envases por cada clase del modelo de PT1 (lata, botella PET, botella de vidrio, brick, pila y
camiseta). Sus QR, para imprimir, están en examples/demo-dpps/.

Los JWT están en migrations/demo_dpps/ (los genera y firma tools/demo_dpps.py con la clave de demo de
Hacendado) y se guardan byte a byte, igual que POST /dpp: mismo DPP, misma credencial, mismo digest y
el anclaje en la cola de la blockchain. Si un envase ya existe (o falta Hacendado) se omite.

Un envase reciclado no se puede volver a reciclar: para repetir la prueba en local, borrar el
volumen de la BD (docker compose down -v) y volver a arrancar.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-15
"""
import base64
import hashlib
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

DEMO_DPPS = Path(__file__).resolve().parent.parent / "demo_dpps"
MANUFACTURER_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"  # Hacendado (0002)


def _payload(jwt: str) -> dict:
    part = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def upgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM entities WHERE entity_id = CAST(:id AS uuid)"),
                    {"id": MANUFACTURER_ID}).first() is None:
        return
    for path in sorted(DEMO_DPPS.glob("*.vc.jwt")):
        jwt = path.read_text(encoding="ascii").strip()
        vc = _payload(jwt)
        subject = vc["credentialSubject"]
        params = {"id": subject["itemNumber"], "product": subject["id"], "manufacturer": MANUFACTURER_ID,
                  "batch": subject["batchNumber"], "packaging": subject["characteristics"]["packagingType"],
                  "issuer": vc["issuer"]["id"], "jwt": jwt,
                  "digest": "0x" + hashlib.sha256(jwt.encode()).hexdigest(),
                  "document": json.dumps(vc, ensure_ascii=False), "valid_from": vc["validFrom"]}
        inserted = bind.execute(sa.text("""
            INSERT INTO dpps (dpp_id, product_id, manufacturer_id, batch_number, packaging_type)
            VALUES (CAST(:id AS uuid), :product, CAST(:manufacturer AS uuid), :batch, :packaging)
            ON CONFLICT DO NOTHING RETURNING dpp_id
        """), params).first()
        if inserted is None:
            continue
        bind.execute(sa.text("""
            INSERT INTO dpp_credentials (dpp_id, version, issuer_did, credential_jwt, credential_digest,
                                         document, valid_from)
            VALUES (CAST(:id AS uuid), 1, :issuer, :jwt, :digest, CAST(:document AS jsonb),
                    CAST(:valid_from AS timestamptz))
        """), params)
        bind.execute(sa.text("""
            INSERT INTO chain_jobs (kind, dpp_id, credential_version, step, step_type)
            VALUES ('ANCHOR', CAST(:id AS uuid), 1, 1, 'DPP_ISSUED');
        """), params)


def downgrade() -> None:
    # Las versiones de un DPP no se pueden borrar (trigger dpp_credentials_immutable): esta
    # migración no se deshace. Para empezar de cero en local, borrar el volumen de la BD.
    pass
