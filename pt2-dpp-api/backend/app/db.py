"""Conexión a PostgreSQL con SQLAlchemy.

El esquema NO se define aquí: la fuente es ../db/schema.sql y se aplica con Alembic
(migrations/). La conexión se abre la primera vez que se usa, no al importar.
"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición."""
    with SessionLocal() as session:
        yield session
