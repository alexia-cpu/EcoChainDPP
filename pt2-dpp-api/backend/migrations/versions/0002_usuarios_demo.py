"""Usuarios de la demo: ADMIN (La_Coordi), el fabricante Hacendado y el ciudadano CalvoCalvet

El contrato no permite crear el primer ADMIN ni usuarios de entidad (POST /auth/register solo
crea ciudadanos). Esta migración los inserta para que existan en TODAS las BD donde arranque la
API (cada uno en local, VM2), sin que nadie tenga que hacer nada: el contenedor ejecuta
`alembic upgrade head` al arrancar.

Solo van los hashes argon2id; las contraseñas (de prueba) están en backend/README.md.
Si ya existen (mismo id o email), no se tocan: no se pisan cambios hechos después.

Los tests no pasan por aquí: crean el esquema desde db/schema.sql y empiezan con la BD vacía.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-10
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Misma entidad y clave pública que examples/demo-keys/0b6d7e3a-...: puede subir tal cual los
# DPP y DTE firmados de examples/.
ENTITY_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"
EMAILS = ("coordi@ecochain.local", "fabricante@ecochain.local", "calvocalvet@ecochain.local")


def upgrade() -> None:
    op.execute(f"""
        INSERT INTO entities (entity_id, name, roles, registered_id, did, public_jwk, eth_address, location)
        VALUES ('{ENTITY_ID}', 'Hacendado', ARRAY['MANUFACTURER','LOGISTICS']::entity_role[],
                'B00000000', 'did:web:api.ecochain.local:v1:entities:{ENTITY_ID}',
                '{{"kty": "EC", "crv": "secp256k1", "x": "6ok-d5hjiJcmoDdwlWbUI-iuKoqBZimUxN016sVrCwA", "y": "75wYqiV2MzL5ATF5tG55vAIDNmRWfixH5DpSB8NLMbw"}}'::jsonb,
                '0xa17e753211146559fd95a0243107563c6b3a66e1', 'Planta demo, Barcelona')
        ON CONFLICT DO NOTHING;

        INSERT INTO users (email, password_hash, display_name, account_type) VALUES
            ('coordi@ecochain.local',
             '$argon2id$v=19$m=65536,t=3,p=4$QHd/SyhhhYKu2U2ubwtt9Q$OGeWA5i1TxWqpgsHlweVVDnOltjR39JOjanlth2G/Oo',
             'La_Coordi', 'ADMIN'),
            ('calvocalvet@ecochain.local',
             '$argon2id$v=19$m=65536,t=3,p=4$4K3tMy4nF3ygeuhdF/0bbQ$EHerxiXg4+I86Awt/L2MCFAYA0WPCI6BJWoW4qGlZfw',
             'CalvoCalvet', 'CITIZEN')
        ON CONFLICT (email) DO NOTHING;

        -- Solo si la entidad Hacendado existe: si otra entidad ya tenía la clave de demo, el
        -- INSERT de arriba no la crea y este usuario se omite (en vez de fallar y no arrancar).
        INSERT INTO users (email, password_hash, display_name, account_type, entity_id)
        SELECT 'fabricante@ecochain.local',
               '$argon2id$v=19$m=65536,t=3,p=4$cEuZkK59p12AcUV5xJr1kw$Fpplri6tabTIpMruoU7NmdsizbMn6um3qC0nH+4Hu7k',
               'Hacendado', 'ENTITY', entity_id
        FROM entities WHERE entity_id = '{ENTITY_ID}'
        ON CONFLICT (email) DO NOTHING;
    """)


def downgrade() -> None:
    # Solo si no tienen datos colgando (DPP, sesiones…); si los tienen, la FK lo impide y avisa.
    op.execute(f"""
        DELETE FROM refresh_tokens WHERE user_id IN (SELECT user_id FROM users WHERE email IN {EMAILS});
        DELETE FROM users WHERE email IN {EMAILS};
        DELETE FROM entities WHERE entity_id = '{ENTITY_ID}';
    """)
