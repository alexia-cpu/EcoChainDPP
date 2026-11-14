"""Cola de la blockchain (chain_jobs): la integración con el contrato de PT5

Crea la tabla chain_jobs (patrón outbox; ver app/blockchain.py) con el bloque
"BEGIN chain_jobs ... END chain_jobs" de db/schema.sql, para no tener dos copias. En una BD nueva,
la 0001 ya la ha creado con el resto del esquema y aquí no se vuelve a crear.

Después pone en la cola lo que ya existía, para que también llegue a la cadena:
  - el alta on-chain de las entidades activas sin cuenta (las de la demo ya están registradas en el
    contrato por el despliegue de PT5: el gateway es idempotente y devuelve su cuenta);
  - el anclaje de cada versión de DPP y de cada evento, con su número de etapa por envase (por orden
    de registro: 1, 2, 3...);
  - la recompensa de los depósitos aceptados que siguen en PENDING.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-14
"""
import re
from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SCHEMA_SQL = Path(__file__).resolve().parents[3] / "db" / "schema.sql"


def _chain_jobs_ddl() -> str:
    match = re.search(r"-- BEGIN chain_jobs.*?\n(.*?)-- END chain_jobs", SCHEMA_SQL.read_text(encoding="utf-8"),
                      re.DOTALL)
    if match is None:
        raise RuntimeError("No encuentro el bloque chain_jobs en db/schema.sql")
    return match.group(1)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.exec_driver_sql("SELECT to_regclass('chain_jobs')").scalar() is None:
        with bind.connection.dbapi_connection.cursor() as cur:  # sin parámetros (como la 0001)
            cur.execute(_chain_jobs_ddl())

    op.execute("""
        INSERT INTO chain_jobs (kind, entity_id)
        SELECT 'REGISTER_ENTITY', entity_id FROM entities
        WHERE active AND chain_account IS NULL
          AND NOT EXISTS (SELECT 1 FROM chain_jobs j WHERE j.entity_id = entities.entity_id)
        ORDER BY created_at;

        WITH stages AS (
            SELECT dpp_id, version AS credential_version, NULL::uuid AS event_id,
                   CASE WHEN version = 1 THEN 'DPP_ISSUED' ELSE 'DPP_VERSION' END AS step_type, created_at AS at
            FROM dpp_credentials
            UNION ALL
            SELECT dpp_id, NULL, event_id, type::text, recorded_at FROM lifecycle_events
        ), numbered AS (
            SELECT *, row_number() OVER (PARTITION BY dpp_id ORDER BY at, credential_version NULLS LAST) AS step
            FROM stages
        )
        INSERT INTO chain_jobs (kind, dpp_id, credential_version, event_id, step, step_type)
        SELECT 'ANCHOR', dpp_id, credential_version, event_id, step, step_type FROM numbered
        WHERE NOT EXISTS (SELECT 1 FROM chain_jobs j WHERE j.kind = 'ANCHOR' AND j.dpp_id = numbered.dpp_id)
        ORDER BY at, dpp_id, step;

        INSERT INTO chain_jobs (kind, dpp_id, deposit_id)
        SELECT 'RECORD_RECYCLING', dpp_id, deposit_id FROM deposits
        WHERE result = 'ACCEPTED' AND reward_status = 'PENDING'
          AND NOT EXISTS (SELECT 1 FROM chain_jobs j WHERE j.deposit_id = deposits.deposit_id)
        ORDER BY created_at;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chain_jobs; DROP TYPE IF EXISTS chain_job_kind;")
