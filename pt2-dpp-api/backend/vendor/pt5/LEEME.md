# Copia del gateway de PT5 (no editar aquí)

Copia **sin cambios** de lo que mantiene Lucas (PT5) en `pt5-blockchain/`:

| Aquí | Original |
|---|---|
| `ecochain_gateway.py` | `pt5-blockchain/clients/python/ecochain_gateway.py` |
| `EcoChainRegistry.json` | `pt5-blockchain/abi/EcoChainRegistry.json` |

Está dentro de `pt2-dpp-api/` porque la imagen Docker de la API solo ve esta carpeta (el contexto
de build es `pt2-dpp-api/`). La usa `app/blockchain.py`.

Si PT5 cambia el original, se vuelve a copiar (desde la raíz del repo):

```bash
cp pt5-blockchain/clients/python/ecochain_gateway.py pt5-blockchain/abi/EcoChainRegistry.json pt2-dpp-api/backend/vendor/pt5/
```

`tests/test_blockchain.py::test_vendored_gateway_is_in_sync` falla si la copia y el original no coinciden.
