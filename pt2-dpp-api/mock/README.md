# Mock de la API de EcoChain (Prism)

Servidor falso que responde **exactamente como dice el contrato** (`dist/openapi.bundled.yaml`), con
datos de ejemplo realistas, entre ellos un DPP firmado de verdad. Se creó para que la app (PT4), el
servicio de visión (PT1) y la blockchain (PT5) se integraran antes de tener el backend. **El backend
ya está implementado** (`backend/`) y es lo que se usa en la integración y en la demo; el mock sigue
siendo útil para desarrollar y probar un cliente sin levantar la API ni la base de datos.

> La web app (PT4) tiene su propio mock (`npm run mock` en `webapp/frontend/`), que arranca Prism
> con este mismo contrato y sus datos de demo.

> El mock **no guarda nada**: siempre devuelve los mismos ejemplos. Sí **valida las peticiones**:
> si mandas un cuerpo que no cumple el contrato, devuelve `422`; si falta el token, `401`.

## 1. Arrancarlo

| Opción | Comando (desde `pt2-dpp-api/`) | Requisitos |
|---|---|---|
| Local | `./mock/run-mock.sh` | Node.js 18+ |
| Local, accesible desde otros PC | `HOST=0.0.0.0 ./mock/run-mock.sh` | Node.js 18+ |
| Docker | `docker compose -f mock/docker-compose.yml up` | Docker |
| Kubernetes (PT3) | ver instrucciones en `mock/k8s/prism-mock.yaml` | clúster |

| Servicio | URL local | Kubernetes (NodePort) |
|---|---|---|
| API REST | `http://localhost:4010` | `http://<IP-nodo>:30410` |
| Identity Resolver (QR) | `http://localhost:4011` | `http://<IP-nodo>:30411` |

⚠️ En el mock las rutas van **sin `/v1`**: `http://localhost:4010/dpp/{id}`. En el backend real van con `/v1`: en local `http://localhost:8000/v1/dpp/{id}` y en la demo (VM2) `https://alana.shark-caiman.ts.net/v1/dpp/{id}`. Haced la URL base configurable.

🌐 **Web app:** el mock tiene **CORS activado**, así que la web app lo puede llamar directamente desde el navegador en `http://localhost:4010`.
Si la web y el mock están en ordenadores distintos, arrancad el mock con `HOST=0.0.0.0` y usad la IP del PC.
Si la web se sirve por HTTPS, el navegador bloqueará las llamadas a un mock por HTTP (*mixed content*): en desarrollo, servid la web también por HTTP.

## 2. Cómo usarlo

- **Autenticación:** en las rutas protegidas basta con enviar `Authorization: Bearer <cualquier cosa>`. Si falta, `401`. El mock no comprueba roles. `POST /auth/login` devuelve un token de ejemplo.
- **Elegir el caso que devuelve:** con la cabecera `Prefer`:
  - `Prefer: example=rejected` → `POST /recycling/deposits` devuelve un depósito **rechazado** (por defecto, aceptado).
  - `Prefer: example=tampered` → `POST /dpp/{id}/verify` devuelve un DPP **manipulado** (por defecto, válido).
  - `Prefer: code=404` (o `401`, `403`, `409`…) → fuerza ese error con su cuerpo RFC 9457.
  - `Prefer: dynamic=true` → datos aleatorios generados a partir del esquema, en vez de los ejemplos.
- **Formato del DPP:** `GET /dpp/{id}` devuelve JSON. Con `Accept: application/vc+jwt` devuelve la credencial firmada tal cual.

### Datos de ejemplo

| Qué | Valor |
|---|---|
| DPP (envase de agua PET) | `6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12` |
| Contenido del QR | `https://id.ecochain.local/dpp/6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12` |
| Fabricante | `0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5` |
| Punto limpio | `11111111-1111-4111-8111-111111111111` |
| Ciudadana (Ana García) | `22222222-2222-4222-8222-222222222222` |
| Sesión de reciclaje | `33333333-3333-4333-8333-333333333333` |

El mock responde con estos datos para **cualquier** id que pongas en la URL.

## 3. Ejemplos con curl

```bash
I=6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12

# Consultar un DPP (público)
curl http://localhost:4010/dpp/$I

# Resolver el QR (Identity Resolver)
curl "http://localhost:4011/dpp/$I?linkType=linkset"

# Login
curl -X POST http://localhost:4010/auth/login -H 'Content-Type: application/json' \
     -d '{"email":"ana.garcia@example.com","password":"correct-horse-battery"}'

# PT1 — registrar un depósito (caso aceptado)
curl -X POST http://localhost:4010/recycling/deposits \
     -H 'Authorization: Bearer test' -H 'Idempotency-Key: 9b2e7c4a-1d3f-4e5a-8b6c-7d8e9f0a1b2c' \
     -H 'Content-Type: application/json' \
     -d '{"productId":"https://id.ecochain.local/dpp/'$I'",
          "classification":{"materialCategory":"plastic","confidence":0.93,"modelVersion":"v1"}}'

# Lo mismo pero forzando el rechazo
curl -X POST http://localhost:4010/recycling/deposits -H 'Prefer: example=rejected' ...   # (mismas cabeceras y cuerpo)

# Registrar un DPP firmado (fabricante)
curl -X POST http://localhost:4010/dpp -H 'Authorization: Bearer test' \
     -H 'Content-Type: application/vc+jwt' --data-binary @examples/dpp-example.vc.jwt
```

## 4. Generar un cliente TypeScript (opcional)

> La web app (PT4) **no usa este cliente**: genera solo los tipos con `openapi-typescript`
> (`npm run gen:api`, ver `webapp/README.md`). Esta sección queda como alternativa para otros clientes.

```bash
# OpenAPI Generator (CLI: npm i -g @openapitools/openapi-generator-cli, o pip install openapi-generator-cli)
openapi-generator-cli generate -i dist/openapi.bundled.yaml -g typescript-fetch -o ecochain-client \
  --additional-properties=supportsES6=true,npmName=ecochain-api-client
```

Genera un cliente en **TypeScript** sin dependencias (usa el `fetch` del navegador), válido para React, Vue, Angular o JavaScript sin framework. Contiene `AuthApi`, `DppApi`, `LifecycleApi`, `RecyclingApi`, `UsersApi` y `EntitiesApi`, con métodos `login()`, `getDpp()`, `openRecyclingSession()`, `createDeposit()`, `listMyDeposits()`… y todos los modelos tipados.

Probado con OpenAPI Generator 7.26: el cliente **compila sin errores** (`tsc`) y se ha probado contra el mock (login, `getDpp`, `getMe`, `createDeposit`).

Ejemplo de uso:

```ts
import { Configuration, AuthApi, DppApi, UsersApi } from './ecochain-client';

const BASE = 'http://localhost:4010';             // mock. Backend real: https://alana.shark-caiman.ts.net/v1

// 1. Login → guardar el token
const { accessToken } = await new AuthApi(new Configuration({ basePath: BASE }))
  .login({ loginRequest: { email, password } });

// 2. El resto de llamadas llevan el token automáticamente
const conf = new Configuration({ basePath: BASE, accessToken: async () => accessToken });
const perfil = await new UsersApi(conf).getMe();
const dpp    = await new DppApi(conf).getDpp({ dppId });   // dpp.decoded = datos legibles del pasaporte
```

Notas:
- El generador avisa de que el soporte de OpenAPI 3.1 está en *beta*. No ha dado errores con este contrato.
- Haced la **URL base configurable** (variable de entorno), porque cambia entre el mock y el backend real.
- `registerDpp` / `addDppVersion` ya envían el JWT con `Content-Type: application/vc+jwt`. En principio, los DPP los sube el fabricante con `tools/dpp_vc.py`, no la web.
- Si cambia el contrato, regenerad el cliente a partir del nuevo `dist/openapi.bundled.yaml`.

## 5. Mantenimiento (PT2)

`dist/` **se genera**, no se edita a mano:

```bash
python3 tools/build_api.py     # empaqueta, añade ejemplos y valida (necesita Node.js)
```

Después, en Kubernetes: actualizar el ConfigMap y reiniciar el Deployment (ver `mock/k8s/prism-mock.yaml`).
