"""Wallet para los ciudadanos que no tienen: la dirección a la que van los ECO del reciclaje

Desde ahora, POST /auth/register genera una wallet si el ciudadano no da la suya
(app/security/wallets.py: solo se guarda la dirección, la clave privada se descarta). Esta
migración hace lo mismo con los ciudadanos que ya existían sin wallet (p. ej. CalvoCalvet, de la 0002).
Cada uno recibe una dirección distinta y aleatoria. Los que ya tenían wallet no se tocan.

El downgrade no hace nada: no se puede saber qué direcciones puso esta migración y cuáles puso el
ciudadano, y borrar una wallet a la que ya pueden haber ido ECO sería peor que dejarla.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-14
"""
import sqlalchemy as sa
from alembic import op

from app.security.wallets import new_wallet_address

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    citizens = conn.execute(sa.text(
        "SELECT user_id FROM users WHERE account_type = 'CITIZEN' AND wallet_address IS NULL")).scalars().all()
    for user_id in citizens:
        conn.execute(sa.text("UPDATE users SET wallet_address = :wallet WHERE user_id = :id"),
                     {"wallet": new_wallet_address(), "id": user_id})


def downgrade() -> None:
    pass
