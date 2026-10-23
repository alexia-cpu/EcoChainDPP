# Issues para el tablero de GitHub — Gabriel (PT2 / PT6)

Para copiar al Project de GitHub. Etiquetas sugeridas entre corchetes.

## Semana 1 (diseño) — hechas

1. **Modelo de datos del DPP (UNTP + ESPR)** [PT2] — `schemas/dpp.schema.json`, `docs/espr-mapping.md` ✅
2. **Especificación OpenAPI de la API** [PT2] — `api/openapi.yaml`, `dist/openapi.bundled.yaml` ✅
3. **Plan de seguridad: firmas y autenticación** [PT6] — `docs/seguridad.md`, `tools/dpp_vc.py` ✅
4. **Mock de la API con Prism** [PT2] — carpeta `mock/` ✅

## Semana 1 — pendientes

5. **Cerrar contratos de interfaz con PT1 y PT5** [PT2] — revisar `docs/interfaces.md` en la reunión
6. **Desplegar el mock en el clúster** [PT2][PT3] — con Alèxia, `mock/k8s/prism-mock.yaml`

## A partir del 27/10 (implementación)

7. **Esqueleto FastAPI + base de datos** [PT2] — proyecto, migraciones desde `db/schema.sql`, Dockerfile
8. **Autenticación** [PT6] — registro, login, refresh, roles y permisos
9. **Endpoints de DPP** [PT2] — registrar, consultar, versiones, verificar (con `verify_vc_jwt()`)
10. **Eventos del ciclo de vida** [PT2] — máquina de estados + DTE firmados (EPCIS dentro de una credencial)
11. **Flujo de reciclaje** [PT2] — sesiones, depósitos y validación cruzada con el ML
12. **Integración con la blockchain** [PT2][PT5] — según `docs/interfaces.md`
13. **Identity Resolver** [PT2] — servicio aparte
14. **Tests** [PT2][PT7] — reglas de rechazo y verificación de firmas
15. **Informe de seguridad** [PT6] — medidas aplicadas y revisión del resto de servicios
