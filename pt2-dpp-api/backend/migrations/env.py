"""Entorno de Alembic: usa la misma DATABASE_URL que la API."""
from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.db import engine  # noqa: E402

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

# Sin modelos ORM: las migraciones son SQL escrito a mano (la fuente es db/schema.sql)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=None, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()
