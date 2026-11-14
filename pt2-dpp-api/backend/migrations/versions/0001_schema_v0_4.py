"""Esquema inicial: db/schema.sql v0.4.0

La fuente del esquema es db/schema.sql (probado en PostgreSQL 16). Esta migración lo
ejecuta tal cual, para no tener dos copias. Los cambios posteriores van en migraciones nuevas
(y también en schema.sql, que debe reflejar siempre el esquema completo).

Revision ID: 0001
Revises:
Create Date: 2026-10-30
"""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# pt2-dpp-api/db/schema.sql (en la imagen Docker: /app/db/schema.sql)
SCHEMA_SQL = Path(__file__).resolve().parents[3] / "db" / "schema.sql"


def _run_sql(sql: str) -> None:
    # Directo al cursor de psycopg y sin parámetros, para que no interprete los "%" de los
    # RAISE EXCEPTION como marcadores. Va dentro de la transacción de la migración.
    with op.get_bind().connection.dbapi_connection.cursor() as cur:
        cur.execute(sql)


def upgrade() -> None:
    _run_sql(SCHEMA_SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    _run_sql("""
        DROP VIEW IF EXISTS user_roles;
        DROP TABLE IF EXISTS chain_jobs, deposits, recycling_sessions, lifecycle_events, dpp_credentials,
                             dpps, refresh_tokens, users, entities CASCADE;
        DROP FUNCTION IF EXISTS no_duplicates(anyarray), require_entity_role(uuid, entity_role),
                                dpp_credentials_immutable(), dpps_identity_immutable(),
                                dpps_manufacturer_role(), forbid_update_delete(),
                                sessions_point_role();
        DROP TYPE IF EXISTS account_type, entity_role, lifecycle_status, lifecycle_event,
                            deposit_result, reward_status, chain_job_kind;
    """)
