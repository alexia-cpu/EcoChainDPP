"""DPP de demo con un dominio que existe: el QR también se abre con la cámara del móvil

Los 12 envases de la 0007 llevan en el QR https://id.ecochain.local/dpp/{id}, un dominio ficticio:
desde la app funcionan (el QR solo se lee como texto), pero la cámara del móvil intenta abrir la URL
y da error. Esta migración:

1. Cambia el CHECK de dpps.product_id: antes exigía https://id.ecochain.local/dpp/{dpp_id}; ahora
   solo la forma https://<host>/.../dpp/{dpp_id}. El dominio lo fija ID_BASE_URL (app/config.py),
   que la API comprueba al registrar un DPP.
2. Borra los 12 DPP de demo de la 0007 (por su id fijo y solo si llevan el dominio ficticio) con todo
   lo que cuelga de ellos: depósitos, eventos de la cadena y trabajos de la cola de la blockchain.
   Las credenciales y los eventos son inmutables (triggers dpp_credentials_immutable_trg y
   lifecycle_events_append_only): aquí se desactivan SOLO durante esta transacción. Lo puede hacer
   el propietario de las tablas (quien aplica las migraciones), no la API en funcionamiento.
   Solo se borran datos de prueba con ids conocidos, nunca DPP de un fabricante real.
3. Carga los mismos 12 envases (mismos ids) firmados de nuevo con el dominio público de VM2
   (https://alana.shark-caiman.ts.net, Tailscale Funnel), donde /dpp/{id} es la página del DPP de
   la web app. Los JWT están en migrations/demo_dpps_0008/ (tools/demo_dpps.py) y se cargan igual que
   en la 0007. Quedan todos sin reciclar.

Los QR impresos de la 0007 dejan de valer (DPP_NOT_FOUND): la hoja nueva es examples/demo-dpps/hoja-qr.png.
En la blockchain no choca nada: dppKey = keccak256(productId) y el productId es otro.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-18
"""
import base64
import hashlib
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

DEMO_DPPS = Path(__file__).resolve().parent.parent / "demo_dpps_0008"
MANUFACTURER_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"  # Hacendado (0002)
OLD_IDS = [f"3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a{n}" for n in
           ("11", "12", "21", "22", "31", "32", "41", "42", "51", "52", "61", "62")]

# Mismo CHECK que db/schema.sql
NEW_CHECK = "product_id LIKE 'https://%/dpp/' || dpp_id::text"


def _payload(jwt: str) -> dict:
    part = jwt.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def _delete_old_demo(bind) -> None:
    ids = bind.execute(sa.text("""
        SELECT dpp_id FROM dpps
        WHERE dpp_id = ANY(CAST(:ids AS uuid[])) AND product_id LIKE 'https://id.ecochain.local/%'
    """), {"ids": OLD_IDS}).scalars().all()
    if not ids:
        return
    p = {"ids": [str(i) for i in ids]}
    op.execute("ALTER TABLE dpp_credentials DISABLE TRIGGER dpp_credentials_immutable_trg")
    op.execute("ALTER TABLE lifecycle_events DISABLE TRIGGER lifecycle_events_append_only")
    # De las hojas a la raíz, por las claves foráneas
    bind.execute(sa.text("""
        DELETE FROM chain_jobs
        WHERE dpp_id = ANY(CAST(:ids AS uuid[]))
           OR deposit_id IN (SELECT deposit_id FROM deposits WHERE dpp_id = ANY(CAST(:ids AS uuid[])))
           OR event_id IN (SELECT event_id FROM lifecycle_events WHERE dpp_id = ANY(CAST(:ids AS uuid[])))
    """), p)
    bind.execute(sa.text("DELETE FROM deposits WHERE dpp_id = ANY(CAST(:ids AS uuid[]))"), p)
    bind.execute(sa.text("DELETE FROM lifecycle_events WHERE dpp_id = ANY(CAST(:ids AS uuid[]))"), p)
    bind.execute(sa.text("DELETE FROM dpp_credentials WHERE dpp_id = ANY(CAST(:ids AS uuid[]))"), p)
    bind.execute(sa.text("DELETE FROM dpps WHERE dpp_id = ANY(CAST(:ids AS uuid[]))"), p)
    op.execute("ALTER TABLE lifecycle_events ENABLE TRIGGER lifecycle_events_append_only")
    op.execute("ALTER TABLE dpp_credentials ENABLE TRIGGER dpp_credentials_immutable_trg")


def _load_new_demo(bind) -> None:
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
            VALUES ('ANCHOR', CAST(:id AS uuid), 1, 1, 'DPP_ISSUED')
        """), params)


def upgrade() -> None:
    # 1. El CHECK: "dpps_check" es el nombre que le dio PostgreSQL en las BD creadas con el schema.sql
    #    anterior; las nuevas ya lo crean como dpps_product_id_check.
    op.execute("ALTER TABLE dpps DROP CONSTRAINT IF EXISTS dpps_check")
    op.execute("ALTER TABLE dpps DROP CONSTRAINT IF EXISTS dpps_product_id_check")
    op.execute(f"ALTER TABLE dpps ADD CONSTRAINT dpps_product_id_check CHECK ({NEW_CHECK})")

    bind = op.get_bind()
    if bind.execute(sa.text("SELECT 1 FROM entities WHERE entity_id = CAST(:id AS uuid)"),
                    {"id": MANUFACTURER_ID}).first() is None:
        return
    _delete_old_demo(bind)   # 2.
    _load_new_demo(bind)     # 3.


def downgrade() -> None:
    # No se deshace: volver a los DPP del dominio ficticio supondría borrar otra vez credenciales
    # firmadas. Para empezar de cero en local, borrar el volumen de la BD.
    pass
