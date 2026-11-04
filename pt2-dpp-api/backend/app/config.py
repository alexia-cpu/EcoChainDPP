"""Configuración por variables de entorno (en Kubernetes, ConfigMap y Secrets).

  DATABASE_URL   conexión a PostgreSQL, formato SQLAlchemy + psycopg 3
                 (por defecto la del docker-compose de desarrollo)
"""
from __future__ import annotations

import os

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://ecochain:ecochain@localhost:5432/ecochain"
)
