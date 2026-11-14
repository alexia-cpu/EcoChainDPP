"""Punto limpio de la demo: la entidad Punt Verd Demo (RECYCLING_POINT) y su usuario PuntVerd

Sin una entidad RECYCLING_POINT no se puede abrir una sesión de reciclaje ni registrar un depósito
(el trigger sessions_point_role lo exige), que es el final de la demo y lo que usa la app de ML.
Va en una migración nueva por el mismo motivo que la 0003: las anteriores ya están aplicadas.

Misma idea que la 0002 y la 0003: solo el hash argon2id (contraseña de prueba en backend/README.md),
clave pública de examples/demo-keys/1b6f675f-..., y si ya existen no se tocan.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-14
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

ENTITY_ID = "1b6f675f-765b-4971-b8d4-bc8fe279d84d"
EMAIL = "puntverd@ecochain.local"


def upgrade() -> None:
    op.execute(f"""
        INSERT INTO entities (entity_id, name, roles, registered_id, did, public_jwk, eth_address, location)
        VALUES ('{ENTITY_ID}', 'Punt Verd Demo', ARRAY['RECYCLING_POINT']::entity_role[],
                'P22222222', 'did:web:api.ecochain.local:v1:entities:{ENTITY_ID}',
                '{{"kty": "EC", "crv": "secp256k1", "x": "4NxYoBRvLsKmbiz-Yjsy1rdqLSpem0y2DQa7o0wXPA0", "y": "bsIQPxuogS39-gN1MQwUxyiVuggH9GsNt5oZeaXe8lE"}}'::jsonb,
                '0xaed656ba1812441004f3c9eccfcd3519dbe6506a', 'Punt verd demo, Barcelona')
        ON CONFLICT DO NOTHING;

        -- Solo si la entidad existe (si otra ya tenía esta clave, se omite en vez de no arrancar)
        INSERT INTO users (email, password_hash, display_name, account_type, entity_id)
        SELECT '{EMAIL}',
               '$argon2id$v=19$m=65536,t=3,p=4$+Us3ocCnms8v5USiBSV1sw$y7nf/P2MfMHXrn27yOYz+LMqRSClZ3OJalKmX3V2N30',
               'PuntVerd', 'ENTITY', entity_id
        FROM entities WHERE entity_id = '{ENTITY_ID}'
        ON CONFLICT (email) DO NOTHING;
    """)


def downgrade() -> None:
    # Si el punto ya tiene sesiones o depósitos, la FK lo impide y avisa (no se borran).
    op.execute(f"""
        DELETE FROM refresh_tokens WHERE user_id IN (SELECT user_id FROM users WHERE email = '{EMAIL}');
        DELETE FROM users WHERE email = '{EMAIL}';
        DELETE FROM entities WHERE entity_id = '{ENTITY_ID}';
    """)
