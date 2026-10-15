# Mock de la API de EcoChain (Prism)

Servidor falso que responde **exactamente como dice el contrato** (`dist/openapi.bundled.yaml`), con
datos de ejemplo realistas, entre ellos un DPP firmado de verdad. Sirve para que la app (PT4), el
servicio de visión (PT1) y la blockchain (PT5) empiecen a integrarse antes de que exista el backend.

> El mock **no guarda nada**: siempre devuelve los mismos ejemplos. Sí **valida las peticiones**:
> si mandas un cuerpo que no cumple el contrato, devuelve `422`; si falta el token, `401`.

## 1. Arrancarlo

| Opción | Comando (desde la raíz del repo) | Requisitos |
|---|---|---|
| Local | `./mock/run-mock.sh` | Node.js 18+ |
| Local, accesible desde otros PC | `HOST=0.0.0.0 ./mock/run-mock.sh` | Node.js 18+ |
| Docker | `docker compose -f mock/docker-compose.yml up` | Docker |
| Kubernetes (PT3) | ver instrucciones en `mock/k8s/prism-mock.yaml` | clúster |

| Servicio | URL local | Kubernetes (NodePort) |
|---|---|---|
| API REST | `http://localhost:4010` | `http://<IP-nodo>:30410` |
| Identity Resolver (QR) | `http://localhost:4011` | `http://<IP-nodo>:30411` |

⚠️ En el mock las rutas van **sin `/v1`**: `http://localhost:4010/dpp/{id}`. En el backend real será `https://api.ecochain.local/v1/dpp/{id}`. Haced la URL base configurable.

📱 **Emulador Android:** `localhost` es el propio emulador. Usad `http://10.0.2.2:4010` para llegar al PC.
En un móvil físico, la IP del PC en la misma red (arrancando con `HOST=0.0.0.0`). Como es HTTP, hay que permitir *cleartext* en la configuración de red de la app de desarrollo.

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
     -d '{"sessionId":"33333333-3333-4333-8333-333333333333",
          "productId":"https://id.ecochain.local/dpp/'$I'",
          "classification":{"packagingType":"PET_BOTTLE_CLEAR","confidence":0.93,"modelVersion":"v1"}}'

# Lo mismo pero forzando el rechazo
curl -X POST http://localhost:4010/recycling/deposits -H 'Prefer: example=rejected' ...   # (mismas cabeceras y cuerpo)

# Registrar un DPP firmado (fabricante)
curl -X POST http://localhost:4010/dpp -H 'Authorization: Bearer test' \
     -H 'Content-Type: application/vc+jwt' --data-binary @examples/dpp-example.vc.jwt
```

## 4. Para PT4 — generar el cliente Android

```bash
# OpenAPI Generator (CLI: npm i -g @openapitools/openapi-generator-cli, o pip install openapi-generator-cli)
openapi-generator-cli generate -i dist/openapi.bundled.yaml -g kotlin -o ecochain-client \
  --library jvm-retrofit2 \
  --additional-properties=serializationLibrary=gson,packageName=cat.fib.ecochain.api,useCoroutines=true
```

Probado con OpenAPI Generator 7.26: genera `AuthApi`, `DppApi`, `LifecycleApi`, `RecyclingApi`, `UsersApi` y `EntitiesApi`, con métodos `login()`, `getDpp()`, `openRecyclingSession()`, `createDeposit()`, `listMyDeposits()`… y todos los modelos. **No se ha podido compilar en nuestro entorno** (sin acceso a Maven Central). Hay que compilarlo en Android Studio.

Notas:
- El generador avisa de que el soporte de OpenAPI 3.1 está en *beta*. No ha dado errores con este contrato.
- `registerDpp` / `addDppVersion` envían el JWT como `String`. Retrofit lo mandará como `text/plain`. Si la app tuviera que subir DPP, añadid `@Headers("Content-Type: application/vc+jwt")` o enviad un `RequestBody` con ese tipo. En principio, los DPP los sube el fabricante con `tools/dpp_vc.py`, no la app.
- Si cambia el contrato, regenerad el cliente a partir del nuevo `dist/openapi.bundled.yaml`.

## 5. Mantenimiento (PT2)

`dist/` **se genera**, no se edita a mano:

```bash
python3 tools/build_api.py     # empaqueta, añade ejemplos y valida (necesita Node.js)
```

Después, en Kubernetes: actualizar el ConfigMap y reiniciar el Deployment (ver `mock/k8s/prism-mock.yaml`).
