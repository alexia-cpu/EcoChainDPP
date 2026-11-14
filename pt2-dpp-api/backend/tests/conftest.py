"""Configuración común de los tests.

Los tests que usan la BD necesitan TEST_DATABASE_URL apuntando a un PostgreSQL de pruebas
(¡se borra entero al empezar!). Si no está definida, esos tests se saltan. El nombre de la BD
tiene que acabar en _test; si no, los tests no arrancan (para no borrar la de desarrollo).

    docker run -d --rm --name ecochain-test-db -e POSTGRES_USER=ecochain \
        -e POSTGRES_PASSWORD=ecochain -e POSTGRES_DB=ecochain_test -p 55432:5432 postgres:16
    TEST_DATABASE_URL=postgresql+psycopg://ecochain:ecochain@localhost:55432/ecochain_test \
        pytest pt2-dpp-api/backend/tests
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
SCHEMA_SQL = BACKEND.parent / "db" / "schema.sql"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

# Antes de importar la app (la configuración se lee al importar)
os.environ["JWT_SECRET"] = "secreto-solo-para-tests-0123456789abcdef"
os.environ["PLATFORM_PRIVATE_JWK"] = (
    BACKEND.parent / "examples" / "demo-keys" / "platform.private.jwk"
).read_text(encoding="utf-8")
os.environ["CORS_ALLOWED_ORIGINS"] = "http://localhost:5173"  # la web app en desarrollo (test_cors.py)
# Sin blockchain real: los tests de la cola usan un gateway falso (test_blockchain.py)
for _var in ("ECOCHAIN_CONTRACT_ADDRESS", "ECOCHAIN_ENV_FILE"):
    os.environ.pop(_var, None)
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers.auth import login_limiter  # noqa: E402


@pytest.fixture(scope="session")
def database():
    """Crea el esquema desde db/schema.sql en una BD vacía (una vez por sesión de tests)."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL no definida")
    from app.db import engine

    # Los tests borran la BD entera: solo se permite una cuyo nombre acabe en _test, para no
    # vaciar por despiste la de desarrollo (ecochain) o una de verdad.
    if not (engine.url.database or "").endswith("_test"):
        pytest.exit(f"TEST_DATABASE_URL apunta a la BD '{engine.url.database}': los tests la borrarían. "
                    "Usa una cuyo nombre acabe en _test (p. ej. ecochain_test).", returncode=1)

    with engine.begin() as conn:
        with conn.connection.dbapi_connection.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            cur.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    return engine


@pytest.fixture
def db(database):
    """BD limpia en cada test."""
    from sqlalchemy import text

    with database.begin() as conn:
        conn.execute(text("TRUNCATE refresh_tokens, users, entities CASCADE"))
    login_limiter.reset()
    return database


@pytest.fixture
def client():
    with TestClient(app) as c:  # "with" ejecuta el arranque (comprueba JWT_SECRET)
        yield c
