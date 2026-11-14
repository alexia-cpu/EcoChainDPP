"""Wallet del ciudadano: la dirección on-chain a la que van los ECO (docs/seguridad.md §3).

recordRecycling(dppKey, citizen, amount) necesita una dirección. Si el ciudadano no da la suya al
registrarse, la API le genera una: un par de claves secp256k1 (la curva de Ethereum) del que solo
se guarda la dirección. La clave privada se descarta en el momento: la API no custodia claves de
usuarios, así que no hay secretos de ciudadanos que robar. A cambio, los ECO de esa dirección
quedan registrados y visibles on-chain (balanceOf), pero no se pueden transferir. Si el ciudadano
quiere usarlos, pone su propia wallet con PATCH /users/me y los siguientes van ahí.
"""
from __future__ import annotations

from cryptography.hazmat.primitives.asymmetric import ec

from .credentials import dpp_vc


def new_wallet_address() -> str:
    """Dirección Ethereum nueva, en minúsculas (como la guarda la BD). La clave no sale de aquí."""
    return dpp_vc.eth_address(ec.generate_private_key(ec.SECP256K1()).public_key()).lower()
