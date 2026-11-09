"""Configuración por variables de entorno (en Kubernetes, ConfigMap y Secrets).

  DATABASE_URL         conexión a PostgreSQL, formato SQLAlchemy + psycopg 3
                       (por defecto la del docker-compose de desarrollo)
  JWT_SECRET           secreto HS256 de los access tokens (Secret de K8s). OBLIGATORIO,
                       mínimo 32 caracteres: sin él la API no arranca
  ACCESS_TOKEN_TTL     validez del access token en segundos (900 = 15 min)
  REFRESH_TOKEN_TTL    validez del refresh token en segundos (604800 = 7 días)
  LOGIN_RATE_LIMIT     intentos de login por minuto, por IP y por email (5)
  PLATFORM_PRIVATE_JWK clave privada de la plataforma, JWK secp256k1 en JSON (Secret de K8s).
                       Sin ella, GET /platform/did.json responde 503 y no se pueden aceptar depósitos
  RECYCLING_SESSION_TTL duración de una sesión de reciclaje en segundos (300 = 5 min)
  ML_CONFIDENCE_THRESHOLD confianza mínima de la clasificación para aceptar un depósito (0.80)
"""
from __future__ import annotations

import os

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://ecochain:ecochain@localhost:5432/ecochain"
)

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "https://api.ecochain.local"
ACCESS_TOKEN_TTL = int(os.getenv("ACCESS_TOKEN_TTL", "900"))
REFRESH_TOKEN_TTL = int(os.getenv("REFRESH_TOKEN_TTL", "604800"))
LOGIN_RATE_LIMIT = int(os.getenv("LOGIN_RATE_LIMIT", "5"))
PLATFORM_PRIVATE_JWK = os.getenv("PLATFORM_PRIVATE_JWK", "")
MAX_CREDENTIAL_BYTES = 256 * 1024  # los DPP de ejemplo ocupan ~5 KB
RECYCLING_SESSION_TTL = int(os.getenv("RECYCLING_SESSION_TTL", "300"))
ML_CONFIDENCE_THRESHOLD = float(os.getenv("ML_CONFIDENCE_THRESHOLD", "0.80"))
RECYCLING_REWARD = 10  # tokens ECO por reciclaje: lo que usa recordRecycling (docs/interfaces.md §2.3)


def check() -> None:
    """Falla al arrancar si falta configuración de seguridad (mejor que fallar en el primer login)."""
    if len(JWT_SECRET) < 32:
        raise RuntimeError("JWT_SECRET no definido o demasiado corto (mínimo 32 caracteres)")
