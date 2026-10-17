# PT2 — DPP y API REST (EcoChain DPP)

Diseño **v0.3.0** del Digital Product Passport y de la API REST, alineado con
**UN Transparency Protocol (UNTP) v0.8.0** — https://untp.unece.org/docs/specification/ —
y con los requisitos del reglamento europeo **ESPR** (ver `docs/espr-mapping.md`).
Responsable: Gabriel Calvo. Estado: **diseño + mock** (fase 13/10–27/10).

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
├── contexts/ecochain-0.2.0.context.jsonld   Contexto JSON-LD de nuestras extensiones
├── api/openapi.yaml                  API REST — FUENTE (OpenAPI 3.1, 22 operaciones)
├── api/resolver.openapi.yaml         Identity Resolver (lo que abre el QR)
├── dist/                             GENERADO: openapi.bundled.yaml (un fichero + ejemplos) y resolver
├── mock/                             Mock con Prism: script, docker-compose, Kubernetes y guía
├── db/schema.sql                     Esquema PostgreSQL
├── tools/dpp_vc.py                   Emitir y verificar DPP como Verifiable Credentials (base del módulo de PT6)
├── tools/build_api.py                Genera dist/ (empaqueta, añade ejemplos, valida)
├── docs/espr-mapping.md              Requisitos del ESPR (UE) → campos del modelo
├── docs/seguridad.md                 Plan de seguridad: firmas, autenticación, matriz de permisos
├── docs/uml/                         Diagramas UML (endpoints, modelo de datos, secuencia del reciclaje)
└── examples/                         DPP de ejemplo v1 y v2 (JSON y firmados), evento EPCIS, claves de demo
```

## 1. Qué hemos tomado de UNTP

| Pieza de UNTP | Cómo la usamos | Spec |
|---|---|---|
| **Digital Product Passport** | El DPP es una *Verifiable Credential* (W3C VCDM 2.0) con `type: [DigitalProductPassport, VerifiableCredential]` y `credentialSubject` de tipo `Product`, con los nombres de campo de UNTP (`materialProvenance`, `packaging.materialUsed`, `massFraction`, `performanceClaim`…). | [product-passport](https://untp.unece.org/docs/specification/product-passport) |
| **Verifiable Credentials profile** | Firma envolvente **JOSE** (`application/vc+jwt`), emisores con **did:web**. El JWT se guarda y se sirve byte a byte. | [VerifiableCredentials](https://untp.unece.org/docs/specification/VerifiableCredentials) |
| **Digital Traceability Events** | Los eventos del ciclo de vida se guardan como **GS1 EPCIS 2.0 `ObjectEvent`**, siempre con hora y lugar. | [traceability-event](https://untp.unece.org/docs/specification/traceability-event) |
| **Identity Resolver** | El QR lleva `https://id.ecochain.local/dpp/{uuid}`; el resolver devuelve un linkset RFC 9264 o redirige a la credencial. | [IdentityResolver](https://untp.unece.org/docs/specification/IdentityResolver) |
| **Vocabularios** | Temas de conformidad UN/CEFACT (p. ej. `greenhouse-gas-emissions`), unidades UNECE Rec 20 (`GRM`, `MLT`, `KGM`), clasificación UN CPC, roles UN/CEFACT (`manufacturer`). | [vocabulary](https://untp.unece.org/docs/vocabulary/) |

## 2. Decisiones de diseño

| Decisión | Elección | Motivo |
|---|---|---|
| Granularidad | `idGranularity: "item"` (1 DPP por envase), con `batchNumber` | UNTP permite model/batch/item; necesitamos item para impedir el doble reciclaje y dar una única recompensa. |
| Firma | JOSE compact JWS, **alg `ES256K`** (secp256k1 + SHA-256, RFC 8812) | UNTP exige JOSE pero no fija algoritmo. Con secp256k1, la misma clave sirve en Ethereum: la firma se puede comprobar on-chain con `ecrecover` (probado, ver sección 6). |
| Identidad del emisor | `did:web:api.ecochain.local:v1:entities:{entityId}`, alojado por la plataforma | UNTP: MUST `did:web`; permite DID alojado por el proveedor si la entidad no tiene dominio propio. El DID document incluye la cuenta blockchain (CAIP-10) para PT5. |
| Datos propios | `characteristics` (objeto abierto de UNTP) con `packagingType`, `wasteStream`, `recyclable` + contexto JSON-LD propio | UNTP recomienda extender con un `@context` aparte y no usar `@vocab`. |
| Huella de carbono | `performanceClaim` con criterio ISO 14067 y tema `greenhouse-gas-emissions` | Es como UNTP modela las afirmaciones de rendimiento (autodeclaradas por el fabricante). |
| Anclaje on-chain | `credentialDigest = sha256(JWT)` | Identifica la versión exacta de la credencial; barato de guardar en un smart contract. |
| Stack propuesto | Python + FastAPI + PostgreSQL | Mismo lenguaje que PT1 y librerías cripto maduras. **Pendiente de confirmar con PT3.** |

## 3. Identificador y QR

- QR del envase: `https://id.ecochain.local/dpp/{itemNumber}` = `credentialSubject.id`.
- El Identity Resolver (servicio aparte) responde:
  - sin parámetros → `302` a la credencial DPP;
  - `?linkType=linkset` → linkset con enlaces `dpp` (la VC) y `dte` (eventos EPCIS).
- Los clientes **no deben extraer nada de la URL** (UNTP lo prohíbe): el punto limpio envía el contenido del QR tal cual en `productId` y la API lo busca.
- El resolver no verifica nada; quien lee el DPP verifica la firma.

## 4. Actualizar un DPP

Un DPP se "actualiza" de dos maneras, porque son dos cosas distintas:

| Qué cambia | Cómo | Quién |
|---|---|---|
| **Contenido** (corregir datos, nueva huella de carbono…) | `POST /dpp/{id}/versions` con una **nueva credencial firmada**. La anterior queda marcada como sustituida y se conserva (`GET /dpp/{id}/versions`) | El fabricante |
| **Estado** del ciclo de vida (enviado, vendido…) | `POST /dpp/{id}/events` → evento EPCIS | Cadena de suministro |

Una credencial firmada no se puede editar, porque la firma dejaría de ser válida. Por eso no hay `PUT`/`PATCH` sobre el DPP. Es el enfoque de UNTP: cada versión es una credencial nueva y el resolver apunta siempre a la vigente. En la BD, `dpp_credentials` guarda todas las versiones y no permite modificarlas ni borrarlas. Ejemplo: `examples/dpp-example.v2.vc.json` (huella de carbono recalculada).

## 5. Ciclo de vida → eventos EPCIS

| Evento API | Desde | Hacia | `bizStep` | `disposition` | Quién |
|---|---|---|---|---|---|
| (alta del DPP) | — | `MANUFACTURED` | `commissioning` | `active` | MANUFACTURER |
| `SHIPPED` | `MANUFACTURED`, `IN_STORE`, `REUSED` | `IN_TRANSIT` | `shipping` | `in_transit` | MANUFACTURER, LOGISTICS |
| `RECEIVED` | `IN_TRANSIT` | `IN_STORE` | `receiving` | `sellable_accessible` | RETAILER, LOGISTICS |
| `SOLD` | `IN_STORE` | `SOLD` | `retail_selling` | `retail_sold` | RETAILER |
| `REUSED` | `SOLD` | `REUSED` | `https://api.ecochain.local/voc/bizstep/refilling` | `active` | MANUFACTURER |
| `RECYCLED` | cualquiera excepto `RECYCLED` | `RECYCLED` (final) | `collecting` | `recycled` | Solo vía `/recycling/deposits` |

`bizStep`/`disposition` vienen del GS1 CBV; `recycled` es una extensión que UNTP menciona para resultados de recuperación. **Mapeo provisional:** revisarlo contra el CBV antes de implementar. Ejemplo completo en `examples/epcis-shipped-event.json`.

## 6. Flujo de reciclaje (validación cruzada)

1. Ciudadano: `POST /recycling/sessions` con el `pointId` (escanea el QR del punto limpio).
2. Punto limpio (PT1): lee el QR del envase y clasifica la imagen.
3. Punto limpio: `POST /recycling/deposits` con `sessionId`, `productId` (QR tal cual), `classification` e `Idempotency-Key`.
4. La API acepta solo si se cumple **todo**: sesión válida · DPP existe · credencial verifica · fabricante activo · no reciclado antes · tipo ML = `characteristics.packagingType` · confianza ≥ 0.80 · `recyclable`.
5. Si se acepta: estado `RECYCLED`, evento EPCIS y llamada a PT5 (registro + tokens). La recompensa queda `PENDING` hasta confirmar la transacción.

Un rechazo devuelve `201` con `result: REJECTED` y `reasons`: el depósito se registra igualmente para auditoría.

## 7. Cómo probarlo

```bash
pip install cryptography jsonschema eth-utils "eth-hash[pycryptodome]"
python3 tools/dpp_vc.py verify --jwt examples/dpp-example.vc.jwt \
    --did-doc examples/demo-keys/0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5.did.json      # valid: true

# Emitir uno nuevo
python3 tools/dpp_vc.py keygen --entity-id <uuid> --out-dir mis-claves
python3 tools/dpp_vc.py issue --key mis-claves/<uuid>.private.jwk --vc mi-dpp.vc.json --out mi-dpp.vc.jwt
```

Comprobado:
- El DPP de ejemplo verifica (cabecera, DID, firma, esquema, emisor = fabricante, fracciones de masa, validez).
- Cambiar un solo campo del payload, o verificar con otra clave, hace fallar la firma.
- La firma ES256K es recuperable con `ecrecover` sobre `sha256(cabecera.payload)` probando `v = 27/28`: devuelve la dirección del DID document. **PT5 puede verificar DPP on-chain con esto.**
- `schema.sql` carga en PostgreSQL 16; los triggers impiden modificar o borrar versiones de una credencial, tener dos versiones vigentes, borrar eventos y aceptar dos veces el mismo envase.
- `dist/openapi.bundled.yaml` es válido y sus 34 ejemplos cumplen su esquema. El mock responde con ellos.

**Para ver la API:** abrir `dist/openapi.bundled.yaml` en https://editor.swagger.io (un solo fichero, con ejemplos).
**Para probarla:** `./mock/run-mock.sh` y seguir `mock/README.md`.
**Si se edita `api/openapi.yaml`:** regenerar con `python3 tools/build_api.py`.

## 8. Seguridad incluida en el diseño (enlace con PT6)

Plan detallado, con la matriz de permisos por rol, en **`docs/seguridad.md`**.

- Verificación completa de la credencial al registrarla y al reciclar (`verify_vc_jwt()` en `tools/dpp_vc.py`, reutilizable en la API).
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
- **Eventos sin firmar por ahora:** se guardan como EPCIS pero no se emiten aún como credenciales `DigitalTraceabilityEvent` firmadas. Es la siguiente mejora natural (mismo `dpp_vc.py`).
- **Códigos de material propios** (`api.ecochain.local/voc/material`); UNTP sugiere clasificaciones reconocidas.
- **Hosts `.local`**: provisionales hasta tener los dominios del despliegue en la FIB.

## 10. Temas a cerrar con el equipo

- **PT1 (Jordi):** lista final de `PackagingType` y umbral de confianza. Su servicio debe devolver el contenido del QR sin transformar + objeto `MLClassification`. Puede probar `POST /recycling/deposits` contra el mock.
- **PT5 (Lucas):** anclar `credentialDigest`; verificar la firma ES256K con `ecrecover(sha256(signingInput), v, r, s)`; red (Sepolia, chainId 11155111, en el DID document); quién paga el gas; tokens por depósito.
- **PT3 (Alèxia):** confirmar stack; desplegar el mock en el clúster (`mock/k8s/prism-mock.yaml`) para que el equipo no tenga que levantarlo en local; el Identity Resolver es un servicio aparte (otro Deployment); dominios definitivos; Secrets para claves.
- **PT4 (Cristian):** generar el cliente de la web app (TypeScript) desde `dist/openapi.bundled.yaml` (comando en `mock/README.md` §4) y desarrollar contra el mock (`http://localhost:4010`); mostrar el DPP a partir de `decoded`.
- **Todos (PT1 + PT4):** cómo obtiene el punto limpio la sesión del ciudadano (`sessionId`). Propuesta en `docs/seguridad.md` §4.

## 11. Próximos pasos (implementación, a partir del 27/10)

1. Esqueleto FastAPI + migraciones (Alembic) a partir de `schema.sql`.
2. Auth (register/login/refresh) y dependencias de rol.
3. Entidades + `did.json` + `POST/GET /dpp` usando `verify_vc_jwt()`.
4. Identity Resolver (servicio mínimo).
5. Eventos de ciclo de vida → EPCIS con la máquina de estados.
6. Flujo de reciclaje con un cliente de PT5 *mockeado* hasta que los contratos estén desplegados.
7. Tests (pytest) de cada regla de rechazo y de verificación.
