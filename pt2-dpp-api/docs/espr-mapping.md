# Requisitos de la UE (ESPR) → modelo de datos EcoChain

Marco legal: **Reglamento (UE) 2024/1781 de diseño ecológico para productos sostenibles (ESPR)**,
que crea el Pasaporte Digital de Producto.

**Por qué seguimos UNTP:** el ESPR fija *qué* tiene que garantizar un DPP, pero los datos
concretos de cada categoría de producto se fijarán más adelante en **actos delegados**, y todavía
no hay ninguno para envases. Por eso usamos como formato técnico **UNTP v0.8.0** (ONU/UNECE), que
está pensado para ser interoperable con el marco europeo. Este documento muestra que el diseño
cubre los requisitos del ESPR.

> Resumen elaborado a partir del texto del reglamento y de guías secundarias. Los números de
> artículo se indican como referencia. Antes de citarlos en la memoria, comprobar la redacción
> exacta en EUR-Lex: https://eur-lex.europa.eu/eli/reg/2024/1781/oj

## 1. Requisitos generales del pasaporte

| Requisito ESPR | Cómo lo cubre EcoChain |
|---|---|
| El DPP está vinculado a un **identificador único de producto** persistente | `credentialSubject.id` = `{ID_BASE_URL}/dpp/{uuid}` (en VM2, `https://alana.shark-caiman.ts.net/dpp/{uuid}`), único por envase |
| **Granularidad** por modelo, lote o unidad (*item*) | `idGranularity: "item"` + `batchNumber`. Elegimos *item* para evitar el doble reciclaje |
| Acceso mediante un **portador de datos** (QR, NFC…) en el producto o el envase | QR con el identificador. Lo resuelve el Identity Resolver (`api/resolver.openapi.yaml`). NFC opcional (PT4) |
| Identificadores y portador según **normas reconocidas internacionalmente**, sin dependencia de un proveedor | URI HTTP abiertas, W3C Verifiable Credentials, DID, GS1 EPCIS, RFC 9264 (linkset) |
| **Autenticidad, fiabilidad e integridad** de los datos; prevención del fraude | Credencial firmada (JOSE ES256K) y verificación completa (`tools/dpp_vc.py`) + anclaje del hash en blockchain (PT5) |
| **Interoperabilidad** técnica y semántica | Modelo y vocabularios de UNTP (clases, temas de conformidad UN/CEFACT, unidades UNECE Rec 20, UN CPC) |
| **Sistema descentralizado**; los datos los mantiene el operador económico | Cada fabricante firma con su propia clave (`did:web` por entidad); cualquiera puede verificar sin confiar en la plataforma |
| **Derechos de acceso** diferenciados (público, autoridades, operadores…) | Datos del DPP públicos (`GET /dpp/{id}`); operaciones de escritura por rol (ver `docs/seguridad.md`) |
| Disponible durante la **vida útil** prevista del producto | Versiones nunca borradas (BD) + hash anclado on-chain |
| **Actualización** de los datos a lo largo de la vida del producto | Nueva versión firmada (`POST /dpp/{id}/versions`) + eventos de ciclo de vida (`POST /dpp/{id}/events`) |
| **No almacenar datos personales** de clientes en el DPP | El DPP no contiene datos del ciudadano. Sus depósitos y recompensas están en tablas aparte, nunca dentro de la credencial |
| Copia de seguridad a través de un proveedor de servicios de DPP independiente | **No cubierto** (fuera del alcance del prototipo). Mitigación parcial: hash anclado en blockchain |
| Registro de DPP de la Comisión Europea | **No cubierto** (no existe aún). El linkset del resolver permitiría añadir el enlace |

## 2. Información del pasaporte (Anexo III y requisitos de información)

| Información requerida | Campo en EcoChain (perfil UNTP) |
|---|---|
| Identificador único del producto | `credentialSubject.id`, `itemNumber` |
| Código comercial / GTIN o equivalente | `productCategory` (UN CPC). El GTIN se puede añadir como `idScheme` alternativo |
| Datos del fabricante (nombre, identificador único de operador) | `relatedParty[role=manufacturer].party` (`name`, `registeredId` = NIF, `id` = DID) |
| Identificador único de la instalación | `producedAtFacility.id` |
| Documentación de conformidad / instrucciones / seguridad | `relatedDocument` (enlaces `Link`). Opcional en el prototipo |
| **Contenido reciclado** | `packaging.materialUsed[].recycledMassFraction` |
| **Huella de carbono** | `performanceClaim` con tema `greenhouse-gas-emissions` y criterio ISO 14067 |
| **Sustancias preocupantes** | `Material.hazardous`. El detalle (`substanceOfConcern` de UNTP) no se usa en el prototipo |
| **Reciclabilidad e información para el reciclaje** | `characteristics.recyclable`, `wasteStream`, `recyclingInstructions` |
| Composición de materiales | `packaging.materialUsed[]` (`materialType`, `massFraction`, `originCountry`) |

## 3. Limitaciones conocidas

- No hay acto delegado para envases: los campos obligatorios del ESPR para nuestro caso aún no existen. El modelo es modular (`characteristics` + `@context` propio + `schemaVersion`) para poder adaptarlo.
- Los envases también están regulados por el **Reglamento de envases y residuos de envases (PPWR)**, que incluye requisitos de etiquetado y reciclabilidad. No se ha analizado en detalle.
- Los dominios `.local` son provisionales. En producción, el identificador debería estar en un dominio controlado por el operador.
