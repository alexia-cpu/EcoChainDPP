# Identity Resolver (PT2)

Servicio al que apunta el QR de cada envase (`https://id.ecochain.local/dpp/{itemId}`). Implementa el contrato `../api/resolver.openapi.yaml` (UNTP Identity Resolver).

| Petición | Respuesta |
|---|---|
| `GET /dpp/{itemId}` | `302` → el DPP en la API (enlace por defecto) |
| `GET /dpp/{itemId}?linkType=linkset` (o `all`) | `200` con la lista de enlaces (RFC 9264) |
| `GET /dpp/{itemId}?linkType=dpp` / `dte` | `302` → el DPP / el historial de eventos |
| `GET /health` | `200 {"status":"ok"}` (para Kubernetes) |
| Id que no es un UUID, o `linkType` desconocido | `404` |

El resolver **no verifica nada**: solo indica dónde están las credenciales. De momento construye los enlaces a partir del id, sin consultar la API (ya implementada): conectarlo para que compruebe que el envase existe está pendiente.

## Docker

```bash
# Desde la raíz del repo
docker build -t ecochain-identity-resolver:latest pt2-dpp-api/resolver
docker run -p 8000:8000 ecochain-identity-resolver:latest
curl -i http://localhost:8000/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12
```

- Imagen `python:3.10-slim`, se ejecuta como usuario sin privilegios (`appuser`).
- Escucha en el puerto **8000** (variable `PORT`).
- Incluye `HEALTHCHECK` sobre `/health`.

**Variables de entorno**

| Variable | Por defecto |
|---|---|
| `PORT` | `8000` |
| `API_BASE_URL` | `https://api.ecochain.local/v1` |
| `ID_BASE_URL` | `https://id.ecochain.local` |

Para Kubernetes: `livenessProbe` y `readinessProbe` sobre `GET /health`, puerto 8000.

## Sin Docker

```bash
pip install -r requirements.txt
uvicorn app:app --port 8000
```

## Tests

```bash
pip install -r requirements.txt pytest httpx pyyaml jsonschema
pytest pt2-dpp-api/resolver/tests
```

Comprueban cada caso de la tabla y que la respuesta del linkset cumple el esquema del contrato.
