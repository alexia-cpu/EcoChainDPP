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
  ID_BASE_URL          dominio de los identificadores de envase: el QR (= credentialSubject.id) de un DPP
                       nuevo tiene que ser {ID_BASE_URL}/dpp/{itemNumber}. Por defecto
                       "https://id.ecochain.local" (ficticio). En VM2, la URL pública (Tailscale Funnel),
                       donde /dpp/{id} es la página del DPP de la web app: así el QR también se abre
                       con la cámara del móvil. https://host[/ruta], sin barra final
  ECOCHAIN_*           blockchain de PT5 (las deja pt5-blockchain/ecochain.sh up en network/data/api.env;
                       ECOCHAIN_ENV_FILE puede apuntar a ese fichero). Sin ellas, la blockchain queda
                       simulada: todo en PENDING (app/blockchain.py)
  CHAIN_RETRY_INTERVAL cada cuántos segundos se reintenta la cola de la blockchain si la red está caída (30)
  CORS_ALLOWED_ORIGINS orígenes (web app) que pueden llamar a la API desde el navegador, separados
                       por comas, p. ej. "https://app.ecochain.local,http://localhost:5173".
                       Vacía (por defecto): sin CORS, ningún navegador de otro origen puede leer
                       las respuestas. "*" no se acepta: la lista tiene que ser explícita
  FORWARDED_ALLOW_IPS  proxies de confianza (IPs o redes CIDR, separadas por comas), p. ej. "172.16.0.0/12".
                       La lee uvicorn, no la app: si la petición llega desde uno de ellos, toma la IP
                       real del cliente de X-Forwarded-For (de derecha a izquierda, saltando los proxies
                       de confianza); si no, ignora la cabecera. Por defecto "127.0.0.1". Sirve para el
                       límite de intentos por IP detrás del Ingress o del puente de la web app.
                       "*" no se acepta: cualquiera podría inventarse la IP y saltarse el límite
"""
from __future__ import annotations

import os
import re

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
MAX_JSON_BODY_BYTES = 64 * 1024  # resto de cuerpos; los reales ocupan < 1 KB (app/security/body_limit.py)
RECYCLING_SESSION_TTL = int(os.getenv("RECYCLING_SESSION_TTL", "300"))
CHAIN_RETRY_INTERVAL = float(os.getenv("CHAIN_RETRY_INTERVAL", "30"))
ML_CONFIDENCE_THRESHOLD = float(os.getenv("ML_CONFIDENCE_THRESHOLD", "0.80"))
ID_BASE_URL = os.getenv("ID_BASE_URL", "https://id.ecochain.local")
CORS_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
# Solo para comprobarla al arrancar: quien la aplica es uvicorn (ProxyHeadersMiddleware).
FORWARDED_ALLOW_IPS = [h.strip() for h in os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1").split(",") if h.strip()]
# ECO por reciclaje según el material del envase (el del DPP firmado, no el que dice el ML): lo que
# la API pasa como amount a recordRecycling (docs/interfaces.md §2.3). Por peso no se puede: el
# punto limpio no tiene báscula y el peso del DPP es declarado. Más a lo que más interesa recoger.
REWARD_BY_MATERIAL = {
    "battery": 20,    # residuo peligroso: lo que más importa que no acabe en la basura
    "clothes": 15,    # poca recogida selectiva
    "metal": 10,      # se recicla indefinidamente
    "glass": 10,
    "plastic": 5,     # el más abundante
    "cardboard": 3,
}


def check() -> None:
    """Falla al arrancar si falta configuración de seguridad (mejor que fallar en el primer login)."""
    if len(JWT_SECRET) < 32:
        raise RuntimeError("JWT_SECRET no definido o demasiado corto (mínimo 32 caracteres)")
    # Lo mismo que exige la BD (CHECK dpps_product_id_check): https y nada detrás del dominio/ruta
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~-]+)*", ID_BASE_URL):
        raise RuntimeError(f"ID_BASE_URL: URL no válida {ID_BASE_URL!r} "
                           "(formato https://host[/ruta], sin barra final)")
    for origin in CORS_ALLOWED_ORIGINS:
        # Un origen es esquema://host[:puerto], sin barra final ni ruta: si no, el navegador no lo
        # reconoce y la web app falla sin pista. Mejor no arrancar.
        if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?", origin):
            raise RuntimeError(f"CORS_ALLOWED_ORIGINS: origen no válido {origin!r} "
                               "(formato https://host[:puerto], sin barra final; '*' no se acepta)")
    if "*" in FORWARDED_ALLOW_IPS:
        # Confiar en cualquiera = cualquier cliente puede poner la IP que quiera en X-Forwarded-For.
        raise RuntimeError("FORWARDED_ALLOW_IPS: '*' no se acepta; indica las IPs o redes de los proxies")
