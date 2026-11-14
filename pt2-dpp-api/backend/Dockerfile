# EcoChain DPP API (PT2 + PT6)
# El contexto es pt2-dpp-api/ (la imagen necesita db/schema.sql). Construir desde la raíz del repo:
#   docker build -t ecochain-api:latest -f pt2-dpp-api/backend/Dockerfile pt2-dpp-api
# Ejecutar (aplica las migraciones y arranca la API):
#   docker run -p 8000:8000 -e DATABASE_URL=postgresql+psycopg://usuario:clave@host:5432/ecochain -e JWT_SECRET=... -e PLATFORM_PRIVATE_JWK=... ecochain-api:latest
FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY db/schema.sql /app/db/schema.sql
# Verificación de firmas: la misma implementación que el script de firma (ver app/security/credentials.py)
COPY tools/dpp_vc.py /app/tools/dpp_vc.py
COPY schemas /app/schemas
COPY backend/alembic.ini .
COPY backend/migrations ./migrations
COPY backend/app ./app
# Gateway de la blockchain de PT5 (copia sin cambios de pt5-blockchain/; ver vendor/pt5/LEEME.md)
COPY backend/vendor ./vendor

# No ejecutar como root dentro del contenedor
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')" || exit 1

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
