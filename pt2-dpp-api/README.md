# PT2 — DPP y API REST (EcoChain DPP)

Diseño **v0.4.0** del Digital Product Passport y de la API REST, alineado con
**UN Transparency Protocol (UNTP) v0.8.0** — https://untp.unece.org/docs/specification/ —
y con los requisitos del reglamento europeo **ESPR** (ver `docs/espr-mapping.md`).
Responsable: Gabriel Calvo. Estado: **API implementada, con las 24 operaciones del contrato** (autenticación, entidades, DPP, eventos del ciclo de vida, reciclaje, wallet del ciudadano y recompensa por material; ver `backend/README.md`), desplegada en VM2 e integrada con la blockchain de PT5 (probada en local, 14/11). Falta una red blockchain compartida y publicar la API fuera de VM2 (sección 11).

## Objetivos de la semana (planificación PT7) → dónde está cada cosa

| Objetivo | Entregable |
|---|---|
| 1a. Estructura JSON del DPP según la UE y UNTP | `schemas/dpp.schema.json`, `examples/dpp-example.vc.json`, `docs/espr-mapping.md` |
| 2a. Endpoints para crear, consultar y actualizar DPP | `api/openapi.yaml`: `POST /dpp`, `GET /dpp/{id}`, `POST /dpp/{id}/versions` (contenido), `POST /dpp/{id}/events` (estado) |
| 2b. `openapi.yaml` para generar el cliente de la web app | **`dist/openapi.bundled.yaml`** (un solo fichero, con ejemplos). Cliente TypeScript generado, compilado y probado contra el mock: ver `mock/README.md` §4 |
| 3a. Plan del módulo de firmas y de la autenticación | `docs/seguridad.md` (+ módulo ya funcionando en `tools/dpp_vc.py`) |
| 4a. Mock para que el equipo pruebe | `mock/` (Prism: local, Docker y Kubernetes). Guía: **`mock/README.md`** |

> Norma del paquete: ante cualquier duda de modelado o formato, se sigue lo que dice UNTP.
> Cuando nos apartamos (o añadimos algo propio), se indica en la sección 9.

```
pt2-dpp-api/
├── schemas/dpp.schema.json           Perfil EcoChain de UNTP Digital Product Passport (JSON Schema 2020-12)
├── schemas/dte.schema.json           Perfil EcoChain de UNTP Digital Traceability Event (eventos del ciclo de vida)
├── contexts/ecochain-0.2.0.context.jsonld   Contexto JSON-LD de nuestras extensiones
├── api/openapi.yaml                  API REST — FUENTE (OpenAPI 3.1, 24 operaciones)
├── api/resolver.openapi.yaml         Identity Resolver (lo que abre el QR)
├── dist/                             GENERADO: openapi.bundled.yaml (un fichero + ejemplos) y resolver
├── mock/                             Mock con Prism: script, docker-compose, Kubernetes y guía
├── db/schema.sql                     Esquema PostgreSQL
├── backend/                          Implementación de la API (FastAPI + PostgreSQL, Dockerfile): ver backend/README.md
├── resolver/                         Identity Resolver (FastAPI, Dockerfile y tests)
├── tools/dpp_vc.py                   Emitir y verificar DPP y DTE como Verifiable Credentials (base del módulo de PT6)
├── tools/build_api.py                Genera dist/ (empaqueta, añade ejemplos, valida)
├── tools/demo_dpps.py                Genera y firma los 12 DPP de demo (migración 0008) y sus QR
├── docs/espr-mapping.md              Requisitos del ESPR (UE) → campos del modelo
├── docs/seguridad.md                 Plan de seguridad: firmas, autenticación, matriz de permisos
└── examples/                         DPP v1 y v2 y eventos DTE (envío, recepción, venta y reciclaje), en JSON y firmados; claves de demo; demo-dpps/ (QR de los DPP de demo)
```

## 1. Qué hemos tomado de UNTP

| Pieza de UNTP | Cómo la usamos | Spec |
|---|---|---|
| **Digital Product Passport** | El DPP es una *Verifiable Credential* (W3C VCDM 2.0) con `type: [DigitalProductPassport, VerifiableCredential]` y `credentialSubject` de tipo `Product`, con los nombres de campo de UNTP (`materialProvenance`, `packaging.materialUsed`, `massFraction`, `performanceClaim`…). | [product-passport](https://untp.unece.org/docs/specification/product-passport) |
| **Verifiable Credentials profile** | Firma envolvente **JOSE** (`application/vc+jwt`), emisores con **did:web**. El JWT se guarda y se sirve byte a byte. | [VerifiableCredentials](https://untp.unece.org/docs/specification/VerifiableCredentials) |
| **Digital Traceability Events** | Cada evento del ciclo de vida es una **credencial firmada** `DigitalTraceabilityEvent` que envuelve un **GS1 EPCIS 2.0 `ObjectEvent`**, siempre con hora y lugar. La firma la entidad que actúa; el reciclaje, la plataforma. | [traceability-event](https://untp.unece.org/docs/specification/traceability-event) |
| **Identity Resolver** | El QR lleva `{ID_BASE_URL}/dpp/{uuid}` (por defecto `https://id.ecochain.local`; en VM2, la URL pública); el resolver devuelve un linkset RFC 9264 o redirige a la credencial. | [IdentityResolver](https://untp.unece.org/docs/specification/IdentityResolver) |
| **Vocabularios** | Temas de conformidad UN/CEFACT (p. ej. `greenhouse-gas-emissions`), unidades UNECE Rec 20 (`GRM`, `MLT`, `KGM`), clasificación UN CPC, roles UN/CEFACT (`manufacturer`). | [vocabulary](https://untp.unece.org/docs/vocabulary/) |

## 2. Decisiones de diseño

| Decisión | Elección | Motivo |
|---|---|---|
| Granularidad | `idGranularity: "item"` (1 DPP por envase), con `batchNumber` | UNTP permite model/batch/item; necesitamos item para impedir el doble reciclaje y dar una única recompensa. |
| Firma | JOSE compact JWS, **alg `ES256K`** (secp256k1 + SHA-256, RFC 8812) | UNTP exige JOSE pero no fija algoritmo. Con secp256k1, la misma clave sirve en Ethereum: la firma se puede comprobar on-chain con `ecrecover` (probado, ver sección 6). |
| Roles de las entidades | Una entidad tiene una **lista** de roles (`MANUFACTURER`, `LOGISTICS`, `RETAILER`, `RECYCLING_POINT`) | Una misma empresa puede tener varias funciones (p. ej. fabrica y distribuye). Tiene un solo DID y una sola clave, y los permisos de todos sus roles. |
| Identidad del emisor | `did:web:api.ecochain.local:v1:entities:{entityId}`, alojado por la plataforma | UNTP: MUST `did:web`; permite DID alojado por el proveedor si la entidad no tiene dominio propio. El DID document incluye la cuenta blockchain (CAIP-10) para PT5. |
| Datos propios | `characteristics` (objeto abierto de UNTP) con `packagingType`, `wasteStream`, `recyclable` + contexto JSON-LD propio | UNTP recomienda extender con un `@context` aparte y no usar `@vocab`. |
| Huella de carbono | `performanceClaim` con criterio ISO 14067 y tema `greenhouse-gas-emissions` | Es como UNTP modela las afirmaciones de rendimiento (autodeclaradas por el fabricante). |
| Anclaje on-chain | `credentialDigest = sha256(JWT)` | Identifica la versión exacta de la credencial; barato de guardar en un smart contract. |
| Stack | Python + FastAPI + PostgreSQL | Mismo lenguaje que PT1 y librerías cripto maduras. La API se entrega como imagen Docker (`ecochain-api`) para que PT3 la despliegue. |

## 3. Identificador y QR

- QR del envase: `{ID_BASE_URL}/dpp/{itemNumber}` = `credentialSubject.id`. El dominio es configurable: por defecto el ficticio `https://id.ecochain.local`; en VM2, `https://alana.shark-caiman.ts.net`, donde la cámara del móvil abre la página del DPP de la web app.
- El Identity Resolver (servicio aparte) responde:
  - sin parámetros → `302` al DPP, eligiendo el formato con `Accept` (negociación de contenido): un **navegador** (quien escanea el QR con la cámara del móvil) va a la página legible de la web app (`{WEBAPP_URL}/dpp/{id}`) y un **programa** recibe el JSON de la API;
  - `?linkType=linkset` → linkset con enlaces `dpp` (JSON de la API y página de la web app) y `dte` (eventos EPCIS).
- Los clientes **no deben extraer nada de la URL** (UNTP lo prohíbe): el punto limpio envía el contenido del QR tal cual en `productId` y la API lo busca.
- El resolver no verifica nada; quien lee el DPP verifica la firma.
- Si un ciudadano escanea el QR del envase con la cámara del móvil, el resolver lo lleva a la página pública `/dpp/:id` de la web app (PT4), que enseña el DPP en formato legible a partir del campo `decoded` de la API. Leer un DPP es público: no hace falta iniciar sesión. Así hay un único camino y nadie interpreta la URL del QR (acordado con Cristian el 14/11).
- **Despliegue de la demo:** solo hay un puerto público (`nattech.fib.upc.edu:40410`), así que el proxy de VM2 separaría por ruta: `/v1` → API, `/id` → resolver (QR: `…/id/dpp/{id}`, con `ID_BASE_URL` acabado en `/id`) y el resto → web app. Los QR de la demo se generan cuando haya URL pública.

## 4. Actualizar un DPP

Un DPP se "actualiza" de dos maneras, porque son dos cosas distintas:

| Qué cambia | Cómo | Quién |
|---|---|---|
| **Contenido** (corregir datos, nueva huella de carbono…) | `POST /dpp/{id}/versions` con una **nueva credencial firmada**. La anterior queda marcada como sustituida y se conserva (`GET /dpp/{id}/versions`) | El fabricante |
| **Estado** del ciclo de vida (enviado, vendido…) | `POST /dpp/{id}/events` con un **DTE firmado** (evento EPCIS dentro de una credencial) | Cadena de suministro |

Una credencial firmada no se puede editar, porque la firma dejaría de ser válida. Por eso no hay `PUT`/`PATCH` sobre el DPP. Es el enfoque de UNTP: cada versión es una credencial nueva y el resolver apunta siempre a la vigente. En la BD, `dpp_credentials` guarda todas las versiones y no permite modificarlas ni borrarlas. Ejemplo: `examples/dpp-example.v2.vc.json` (huella de carbono recalculada).

## 5. Ciclo de vida → eventos (DTE)

La entidad firma un DTE con un `ObjectEvent` y lo sube a `POST /dpp/{id}/events`. La API deduce el tipo
de evento a partir de `bizStep` + `disposition` (tabla), comprueba que alguno de los roles de la entidad lo permite
y que la transición de estado es válida.

| Evento API | Desde | Hacia | `bizStep` | `disposition` | Quién |
|---|---|---|---|---|---|
| (alta del DPP) | — | `MANUFACTURED` | `commissioning` | `active` | MANUFACTURER |
| `SHIPPED` | `MANUFACTURED`, `IN_STORE`, `REUSED` | `IN_TRANSIT` | `shipping` | `in_transit` | MANUFACTURER, LOGISTICS |
| `RECEIVED` | `IN_TRANSIT` | `IN_STORE` | `receiving` | `sellable_accessible` | RETAILER, LOGISTICS |
| `SOLD` | `IN_STORE` | `SOLD` | `retail_selling` | `retail_sold` | RETAILER |
| `REUSED` | `SOLD` | `REUSED` | `https://api.ecochain.local/voc/bizstep/refilling` | `active` | MANUFACTURER |
| `RECYCLED` | cualquiera excepto `RECYCLED` | `RECYCLED` (final) | `collecting` | `recycled` | Solo vía `/recycling/deposits` |

`bizStep`/`disposition` vienen del GS1 CBV; `recycled` es una extensión que UNTP menciona para resultados de recuperación. Implementado así en `backend/app/routers/lifecycle.py`: se comparan los nombres cortos (`shipping`, no la URI completa del CBV); otra combinación → 400. Además, un fabricante solo registra eventos sobre sus DPP (salvo que su entidad también tenga el rol que permite el evento) y `eventTime` no puede ser anterior al último evento del DPP.
Ejemplos firmados, todos del mismo envase (`6f1c2b8e-…`): `dte-shipped-example` (envío, 14/10; lo firma el fabricante Hacendado, que también tiene rol LOGISTICS), `dte-received-example` (recepción, 15/10) y `dte-sold-example` (venta, 16/10), los dos firmados por la tienda Supermercats Cal Jordi, y `dte-recycled-example` (lo firma la plataforma). **Para la demo, súbelos en este orden**, después de `dpp-example.vc.jwt`: envío → recepción → venta. Desordenados, la API responde `409` (transición inválida), y es lo correcto.

## 6. Flujo de reciclaje (validación cruzada)

1. Ciudadano: `POST /recycling/sessions` con el `pointId` (escanea el QR del punto limpio).
2. Punto limpio (PT1): lee el QR del envase y clasifica la imagen.
3. Punto limpio: `POST /recycling/deposits` con `productId` (QR tal cual), `classification` e `Idempotency-Key`.
4. La API acepta solo si se cumple **todo**: sesión válida · DPP existe · credencial verifica · fabricante activo · no reciclado antes · categoría del ML = categoría de `characteristics.packagingType` · confianza ≥ 0.80 · `recyclable`.
5. Si se acepta: estado `RECYCLED`, la plataforma emite y firma el DTE de reciclaje, y llamada a PT5 (registro + tokens a la wallet del ciudadano). La recompensa queda `PENDING` hasta confirmar la transacción.

**Recompensa según el material del DPP** (no el del ML): pila 20 ECO, ropa 15, metal 10, vidrio 10, plástico 5, cartón 3. Más a lo que más interesa recoger (la pila es un residuo peligroso). Por peso no se puede: el punto limpio no tiene báscula y el peso del DPP es declarado.

**Wallet del ciudadano:** al registrarse, si no da la suya, la API le genera una y guarda solo la dirección (la clave privada se descarta; `docs/seguridad.md` §3).

Un rechazo devuelve `201` con `result: REJECTED` y `reasons`: el depósito se registra igualmente para auditoría.

## 7. Cómo probarlo

```bash
pip install cryptography jsonschema eth-utils "eth-hash[pycryptodome]"
python3 tools/dpp_vc.py verify --jwt examples/dpp-example.vc.jwt \
    --did-doc examples/demo-keys/0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5.did.json      # valid: true

# Un evento (DTE): detecta el tipo solo
python3 tools/dpp_vc.py verify --jwt examples/dte-recycled-example.vc.jwt \
    --did-doc examples/demo-keys/platform.did.json                                  # valid: true

# Emitir uno nuevo
python3 tools/dpp_vc.py keygen --entity-id <uuid> --out-dir mis-claves
python3 tools/dpp_vc.py issue --key mis-claves/<uuid>.private.jwk --vc mi-dpp.vc.json --out mi-dpp.vc.jwt
```

Comprobado:
- El DPP de ejemplo verifica (cabecera, DID, firma, esquema, emisor = fabricante, fracciones de masa, validez).
- Los cuatro DTE de ejemplo verifican, y la API acepta la cadena completa tal cual (`test_example_chain_is_accepted_byte_by_byte`); si se cambia el `bizStep` falla la firma, y si el emisor no es la entidad que lo sube falla `issuerIsActor`.
- Cambiar un solo campo del payload, o verificar con otra clave, hace fallar la firma.
- La firma ES256K es recuperable con `ecrecover` sobre `sha256(cabecera.payload)` probando `v = 27/28`: devuelve la dirección del DID document. **PT5 puede verificar DPP on-chain con esto.**
- `schema.sql` carga en PostgreSQL 16; los triggers impiden modificar o borrar versiones de una credencial, tener dos versiones vigentes, borrar eventos y aceptar dos veces el mismo envase. También rechaza entidades sin roles o con roles repetidos, un DPP de una entidad que no es fabricante, una sesión en una entidad que no es punto limpio y un evento cuyo emisor no es quien actúa.
- `dist/openapi.bundled.yaml` es válido y sus 37 ejemplos cumplen su esquema. El mock responde con ellos.

**Para ver la API:** abrir `dist/openapi.bundled.yaml` en https://editor.swagger.io (un solo fichero, con ejemplos).
**Para probarla:** `./mock/run-mock.sh` y seguir `mock/README.md`.
**Si se edita `api/openapi.yaml`:** regenerar con `python3 tools/build_api.py`.

## 8. Seguridad incluida en el diseño (enlace con PT6)

Plan detallado, con la matriz de permisos por rol, en **`docs/seguridad.md`**.

- Verificación completa de la credencial al registrarla y al reciclar (`verify_vc_jwt()` en `tools/dpp_vc.py`, reutilizable en la API). Los eventos también se verifican (`verify_dte_jwt()`).
- Dos tipos de usuario (ciudadano y usuario de entidad) y entidades con varios roles: ver `docs/seguridad.md` §2.0.
- La entidad nunca entrega su clave privada: solo registra la pública (la BD rechaza JWK con `d`).
- El emisor de la VC debe ser el fabricante declarado **y** la entidad del usuario autenticado.
- JWT de sesión corto (15 min) + refresh rotatorio guardado como hash; argon2id; rate limit en login.
- Autorización por rol **y** por propiedad: `/users/me/*` usa el id del token; recurso ajeno → `404`.
- Anti-doble reciclaje en la API y en la BD; credenciales y eventos inmutables en la BD.
- `Idempotency-Key` en depósitos.
- Pendiente (UNTP lo exige, lo dejamos para después del prototipo): revocación con **Bitstring Status List** (`credentialStatus`). El campo `notRevoked` ya está en la respuesta de verificación.

## 9. Dónde nos apartamos de UNTP (y por qué)

- **Perfil más estricto:** exigimos campos que en UNTP son opcionales (`itemNumber`, `batchNumber`, `packaging`, `relatedParty` con fabricante, `characteristics`). Un DPP nuestro sigue siendo válido para UNTP.
- **DID alojado por la plataforma** en lugar de en el dominio de cada fabricante (UNTP lo permite, pero recomienda dominio propio).
- **Un evento por DTE y un envase por evento:** UNTP permite agrupar varios eventos en una credencial y varios envases en un evento; la API acepta uno de cada para simplificar (y porque el digest de cada DTE es único en la BD).
- **DTE de reciclaje firmado por la plataforma** y no por el punto limpio, porque es la API quien valida el depósito.
- **Códigos de material propios** (`api.ecochain.local/voc/material`); UNTP sugiere clasificaciones reconocidas.
- **Hosts `.local`**: provisionales hasta tener los dominios del despliegue en la FIB.

## 10. Temas a cerrar con el equipo

- **PT1 (Jordi):** clases cerradas (`plastic, glass, cardboard, metal, battery, clothes`), sin clase "Altres", y umbral 0.80. Su app, en el móvil del punto limpio, hace login con el usuario `PuntVerd` y llama a `POST /recycling/deposits` con el contenido del QR sin transformar + objeto `MLClassification` (`materialCategory`, no `packagingType`; formato en `docs/interfaces.md` §1). Ya no envía `sessionId`. Pendiente: un DPP de demo con su QR para que pruebe.
- **PT5 (Lucas):** contrato `EcoChainRegistry` hecho (`pt5-blockchain/`): anclaje con `ecrecover`, una cuenta on-chain por empresa, ERC-20 `ECO` que va a la wallet del ciudadano (siempre tiene una). Hoy `recordRecycling` recibe la cantidad y la API la calcula según el material (§6). Propuesta en curso (14/11): fijar los valores **en el contrato**, para que una API comprometida no pueda acuñar lo que quiera, con una sola función `recordRecycling(dppKey, citizen, uint8 material)` y los valores públicos; la API pasaría el material en vez de la cantidad. Integración en `docs/interfaces.md` §2. Desde el 14/11 hay red Besu local (`ecochain.sh up`) y gateway Python, y la API ya los usa. Pendiente: que la red corra en un sitio compartido (VM2). Los DID documents ya usan su chainId (`eip155:202611`).
- **PT3 (Alèxia):** la API (`ghcr.io/alexia-cpu/ecochaindpp-api`) y PostgreSQL 16 ya se despliegan en VM2 con Podman (`docker-compose.yml` y `scripts/deploy.sh` de la raíz). En su `.env.production`: `DATABASE_URL`, `JWT_SECRET`, `PLATFORM_PRIVATE_JWK`, `CORS_ALLOWED_ORIGINS` con el dominio de la web app y `FORWARDED_ALLOW_IPS` con la IP o red del proxy que hay delante de la API (límite de intentos por IP). Comprobado el 14/11 por SSH: imagen al día, migraciones aplicadas, login, DID y DPP correctos. Pendiente: (1) **no hay URL pública** (el NAT `nattech.fib.upc.edu:40410` → puerto 8080 de VM2, donde no escucha nada); (2) la API ve todas las peticiones desde `10.89.0.17` (red de Podman), así que el límite de login se comparte entre todos. Propuesta: un nginx en VM2 en el 8080 que pase `X-Forwarded-For` y `FORWARDED_ALLOW_IPS=10.89.0.0/24`. Pedido a la FIB un dominio HTTPS o IP pública. Después: CORS, desplegar el Identity Resolver (servicio aparte) y los dominios definitivos.
- **PT4 (Cristian):** generar el cliente de la web app (TypeScript) desde `dist/openapi.bundled.yaml` (comando en `mock/README.md` §4) e ir pasando del mock a la API real; mostrar el DPP a partir de `decoded`. Pantallas según `roles` del usuario (ciudadano / entidad). Ciudadano: escanear el QR del punto limpio y abrir la sesión, sesión activa con su caducidad, botón para terminarla (`docs/seguridad.md` §5) y sus depósitos con la recompensa. En su puente Go, las sesiones y `/users/me/deposits` aún responden datos inventados: hay que pasarlos a la API. Pendiente de confirmar quién firma en la demo: la propuesta es que firme el script `tools/dpp_vc.py` y la web app suba el `.vc.jwt`.
- **Todos:** el contrato no permite crear el primer ADMIN ni usuarios de entidad. Resuelto con las migraciones `0002`, `0003` (la tienda Supermercats Cal Jordi) y `0004` (el punto limpio Punt Verd Demo), que crean los usuarios de la demo en cualquier BD donde arranque la API (credenciales de prueba en `backend/README.md`).

## 11. Próximos pasos

Hecho: esqueleto FastAPI + Alembic, autenticación y roles, entidades (alta, consulta y `PATCH`) + `did.json`, DPP, Identity Resolver, flujo de reciclaje, eventos de la cadena de suministro (`POST /dpp/{id}/events`) e historial público, CORS, IP real detrás del proxy (`FORWARDED_ALLOW_IPS`), usuarios de la demo (migraciones `0002`–`0004`), wallet del ciudadano y recompensa por material (`0005`), integración con la blockchain de PT5 con una cola de transacciones (`0006`, probada en local con la red Besu de Lucas), despliegue en VM2 y tests de cada regla de rechazo y de verificación. **Están las 24 operaciones del contrato.**

1. **API pública en VM2** (con PT3): nginx delante de la API, `FORWARDED_ALLOW_IPS` y, si la FIB lo da, HTTPS. Después, `CORS_ALLOWED_ORIGINS` para la web app.
2. **Blockchain en VM2** (con PT3 y PT5): la integración está hecha (`docs/interfaces.md` §2.4), pero la red Besu solo corre en local. Falta que corra donde la API de VM2 la alcance y poner las `ECOCHAIN_*` en `.env.production`. Hasta entonces, en VM2 todo queda en `PENDING`.
3. Desplegar el Identity Resolver (ya redirige los navegadores a la web app con `WEBAPP_URL`) y generar los QR de la demo con la URL pública. Opcional: que compruebe en la API que el envase existe.
4. **Informe de seguridad PT6** (09/12), con los riesgos aceptados del prototipo: HTTP si no hay HTTPS, un ciudadano a la vez por punto, wallets generadas sin clave (ECO no transferibles).
5. Opcionales: revocación (Bitstring Status List) y Digital Identity Anchor.
