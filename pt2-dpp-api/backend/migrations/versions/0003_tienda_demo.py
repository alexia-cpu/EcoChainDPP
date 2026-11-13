"""Tienda de la demo: la entidad Supermercats Cal Jordi (RETAILER) y su usuario CalJordi

Sin una entidad RETAILER no se puede enseñar la cadena completa: Hacendado (MANUFACTURER +
LOGISTICS) envía y recibe, pero solo una tienda puede registrar la venta (SOLD). Va en una
migración nueva y no en la 0002 porque la 0002 ya está aplicada en las BD existentes: cambiarla
no tendría efecto en ellas.

Misma idea que la 0002: solo el hash argon2id (contraseña de prueba en backend/README.md), clave
pública de examples/demo-keys/31c3ba83-..., y si ya existen no se tocan.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-12
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ENTITY_ID = "31c3ba83-5a6c-4083-9a37-d9a60bd266ed"
EMAIL = "caljordi@ecochain.local"


def upgrade() -> None:
    op.execute(f"""
        INSERT INTO entities (entity_id, name, roles, registered_id, did, public_jwk, eth_address, location)
        VALUES ('{ENTITY_ID}', 'Supermercats Cal Jordi', ARRAY['RETAILER']::entity_role[],
                'B11111111', 'did:web:api.ecochain.local:v1:entities:{ENTITY_ID}',
                '{{"kty": "EC", "crv": "secp256k1", "x": "mYBP0x0X_oAu7HiyC5N-z1Zlz7BNNsvONQ-SQ3iq_5E", "y": "MWLXUe3EQ2BDRhz8g95moxCZ6tJ93_iCI8G31tzta4o"}}'::jsonb,
                '0x264b2fd8a1a1d6f6b7619eb5fd018d2bf4225c4e', 'Botiga demo, Barcelona')
        ON CONFLICT DO NOTHING;

        -- Solo si la entidad existe (si otra ya tenía esta clave, se omite en vez de no arrancar)
        INSERT INTO users (email, password_hash, display_name, account_type, entity_id)
        SELECT '{EMAIL}',
               '$argon2id$v=19$m=65536,t=3,p=4$FvXxUJHwypbZcf2A/tsoow$pmFzi4NJUA5IGLmlS5FlnzR2ZgxJ+Et2Ug1KDxzidQ0',
               'CalJordi', 'ENTITY', entity_id
        FROM entities WHERE entity_id = '{ENTITY_ID}'
        ON CONFLICT (email) DO NOTHING;
    """)


def downgrade() -> None:
    # Si la tienda ya ha registrado eventos, la FK lo impide y avisa (los eventos no se borran).
    op.execute(f"""
        DELETE FROM refresh_tokens WHERE user_id IN (SELECT user_id FROM users WHERE email = '{EMAIL}');
        DELETE FROM users WHERE email = '{EMAIL}';
        DELETE FROM entities WHERE entity_id = '{ENTITY_ID}';
    """)
