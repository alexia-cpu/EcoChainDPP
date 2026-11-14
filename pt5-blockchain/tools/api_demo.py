"""Cliente de ejemplo: lo que hará el BlockchainGateway de PT2 (pt2-dpp-api/docs/interfaces.md §2.3-2.4).

Se conecta a la red privada, lee, registra un reciclaje (recordRecycling), espera la confirmación y
prueba el error de un reintento. No forma parte de la API: es la referencia para implementarla.
Explicado paso a paso en RECORRIDO_RED.md (fase 9).

    python3 -m venv .venv && .venv/bin/pip install web3
    RPC_URL=http://127.0.0.1:8545 CHAIN_ID=202611 \
    CONTRACT_ADDRESS=$(jq -r .address deployments/ecochain.json) \
    PLATFORM_PRIVATE_KEY=$(cat network/data/accounts/platform.key) \
    ABI_PATH=abi/EcoChainRegistry.json  .venv/bin/python tools/api_demo.py

PRODUCT_ID cambia el envase (cada uno solo cobra una vez). Probado con web3.py 8.0.0.
"""
import json
import os
import sys

from web3 import Web3
from web3.exceptions import ContractLogicError
from web3.logs import DISCARD

RPC_URL = os.environ["RPC_URL"]
CHAIN_ID = int(os.environ["CHAIN_ID"])
CONTRACT_ADDRESS = Web3.to_checksum_address(os.environ["CONTRACT_ADDRESS"])
PLATFORM_KEY = os.environ["PLATFORM_PRIVATE_KEY"]
ABI = json.load(open(os.environ["ABI_PATH"]))
ABI = ABI["abi"] if isinstance(ABI, dict) else ABI

# 1. Conexión: comprobar que hay nodo y que es NUESTRA red (no firmar nunca para otra)
w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 10}))
if not w3.is_connected():
    sys.exit(f"Sin conexión con {RPC_URL}")
if w3.eth.chain_id != CHAIN_ID:
    sys.exit(f"chainId {w3.eth.chain_id} != {CHAIN_ID}: red equivocada")
platform = w3.eth.account.from_key(PLATFORM_KEY)
registry = w3.eth.contract(address=CONTRACT_ADDRESS, abi=ABI)
print(f"Conectado a {RPC_URL}: chainId {w3.eth.chain_id}, bloque {w3.eth.block_number}")
print(f"Cuenta de la plataforma: {platform.address}")

# 2. Datos de un depósito aceptado (en PT2 vienen del endpoint POST /recycling/.../deposits)
product_id = os.getenv("PRODUCT_ID", "https://id.ecochain.local/01/08412345000017/21/DEMO-API-0001")  # URL del QR
dpp_key = Web3.keccak(text=product_id)                                       # interfaces.md §2.1
citizen = Web3.to_checksum_address("0x000000000000000000000000000000000000c1c2")
amount = 10                                                                   # metal = 10 ECO

# 3. Lecturas (eth_call): gratis, inmediatas, sin transacción
print(f"Saldo antes: {registry.functions.balanceOf(citizen).call()} ECO")
if registry.functions.recycled(dpp_key).call():
    sys.exit("Este envase ya cobró su recompensa (ALREADY_RECYCLED)")

# 4. Escritura: construir, firmar EN LA API y enviar ya firmada
tx = registry.functions.recordRecycling(dpp_key, citizen, amount).build_transaction({
    "from": platform.address,
    "chainId": CHAIN_ID,
    "nonce": w3.eth.get_transaction_count(platform.address, "pending"),
    "gasPrice": 0,  # gas gratis en la red privada
})
signed = platform.sign_transaction(tx)
tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
print(f"Enviada {tx_hash.to_0x_hex()}  → la API respondería ya: reward.status = PENDING")

# 5. Confirmación: esperar el recibo (en PT2 lo hará un worker, no la petición HTTP)
receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30, poll_latency=0.5)
status = "CONFIRMED" if receipt.status == 1 else "FAILED"
print(f"Recibo: bloque {receipt.blockNumber}, gas {receipt.gasUsed}, status {receipt.status} → {status}")
for event in registry.events.Recycled().process_receipt(receipt, errors=DISCARD):
    print(f"Evento Recycled: dppKey={event.args.dppKey.hex()} citizen={event.args.citizen} amount={event.args.amount}")
print(f"Saldo después: {registry.functions.balanceOf(citizen).call()} ECO")

# 6. Error esperado: reintentar el mismo envase. Se simula con eth_call (no gasta nonce ni crea bloque)
try:
    registry.functions.recordRecycling(dpp_key, citizen, amount).call({"from": platform.address})
except ContractLogicError as error:
    print(f"Reintento rechazado por el contrato: {error}")
