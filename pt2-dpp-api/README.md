# PT2 — API REST de EcoChain DPP

Responsable: Gabriel Calvo. Estado: **especificación** 

| Fichero | Qué es |
|---|---|
| `api/openapi.yaml` | Contrato de la API REST (OpenAPI 3.1, 22 operaciones). **Fuente: se edita aquí** |
| `api/resolver.openapi.yaml` | Contrato del Identity Resolver (el servicio al que apunta el QR) |
| `schemas/dpp.schema.json` | Modelo de datos del Digital Product Passport (perfil de UNTP v0.8.0) |
| `dist/openapi.bundled.yaml` | **Generado.** La API en un solo fichero y con ejemplos. Es el que hay que usar para Swagger y para generar el cliente Android. No editar a mano |

## Ver la API

Abrir `dist/openapi.bundled.yaml` en https://editor.swagger.io (File → Import file).

## Generar el cliente Android (PT4)

```bash
openapi-generator-cli generate -i dist/openapi.bundled.yaml -g kotlin -o ecochain-client \
  --library jvm-retrofit2 \
  --additional-properties=serializationLibrary=gson,packageName=cat.fib.ecochain.api,useCoroutines=true
```
### Correcció !!!!!!!:
generar un client JavaScript/TypeScript per a la Web App executant:
npx @openapitools/openapi-generator-cli generate -i dist/openapi.bundled.yaml -g typescript-axios -o webapp/src/api-client

## Grupos de endpoints

- **auth**: registro, login, refresh del token
- **users**: perfil (`/users/me`) e historial de reciclaje
- **entities**: alta de empresas y su identidad digital (DID)
- **dpp**: registrar, consultar, versionar y verificar pasaportes
- **lifecycle**: eventos del ciclo de vida (EPCIS)
- **recycling**: sesiones en el punto limpio y depósitos (validación cruzada DPP + ML)

Más adelante se subirán: base de datos, herramienta de firma, mock con Prism y documentación.
