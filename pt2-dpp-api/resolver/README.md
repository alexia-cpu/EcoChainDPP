# Identity Resolver (PT2)

Servicio al que apuntaría el QR de cada envase (`{ID_BASE_URL}/dpp/{itemId}`; por defecto `https://id.ecochain.local`). Implementa el contrato `../api/resolver.openapi.yaml` (UNTP Identity Resolver).

| Petición | Respuesta |
|---|---|
| `GET /dpp/{itemId}` | `302` → el DPP: un navegador va a la página de la web app (si hay `WEBAPP_URL`); un programa, al JSON de la API (enlace por defecto) |
| `GET /dpp/{itemId}?linkType=linkset` (o `all`) | `200` con la lista de enlaces (RFC 9264) |
| `GET /dpp/{itemId}?linkType=dpp` / `dte` | `302` → el DPP (con el mismo criterio) / el historial de eventos |
| `GET /health` | `200 {"status":"ok"}` (para Kubernetes) |
| Id que no es un UUID, o `linkType` desconocido | `404` |

**Negociación de contenido:** el enlace `dpp` tiene dos formatos, el JSON de la API (`application/json`, el de por defecto) y la página de la web app (`text/html`). El resolver mira la cabecera `Accept`: un navegador pide `text/html` antes que nada, así que quien escanea el QR con la cámara del móvil llega a la página legible; `curl` o cualquier programa (`*/*` o `application/json`) recibe el JSON. Responde con `Vary: Accept`. Es lo que hace un resolver GS1 Digital Link / ISO 18975, en el que se basa UNTP, y evita que la web app tenga que sacar el id de la URL.

```bash
curl -i http://localhost:8000/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12                            # → API (JSON)
curl -i -H "Accept: text/html" http://localhost:8000/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12     # → web app
```

**Despliegue:** en la demo no se desplegó (PT3 tiene unos manifests de Kubernetes de prueba en `k8s/`, que no se usan en VM2). Con `ID_BASE_URL=https://alana.shark-caiman.ts.net` el QR ya lleva a la página del DPP de la web app, y un programa usa `GET /v1/dpp/{id}` de la API.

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
| `ID_BASE_URL` | `https://id.ecochain.local` (lo que va en el QR; detrás de un proxy con prefijo, p. ej. `http://host:40410/id`) |
| `WEBAPP_URL` | vacía: sin página, todo va al JSON. Con la URL base de la web app (p. ej. `https://app.ecochain.local`), los navegadores van a `{WEBAPP_URL}/dpp/{itemId}` |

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
