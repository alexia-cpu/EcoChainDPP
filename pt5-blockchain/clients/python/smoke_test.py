"""Prueba de humo del EcoChainGateway contra la red real: el flujo que hará la API, de principio a fin.

    pip install web3
    python clients/python/smoke_test.py network/data/api.env

Usa el JWT de ejemplo de PT2 (firmado con la clave de Hacendado) y envases nuevos en cada ejecución.
Sale con código 1 si algo no se comporta como espera la API.
"""
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecochain_gateway import EcoChainGateway  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
JWT = (REPO / "pt2-dpp-api" / "examples" / "dpp-example.vc.jwt").read_text().strip()
HACENDADO = "did:web:api.ecochain.local:v1:entities:0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"
HACENDADO_ISSUER = "0xa17e753211146559fd95a0243107563c6b3a66e1"
CALJORDI_ISSUER = "0x264b2fd8a1a1d6f6b7619eb5fd018d2bf4225c4e"
CITIZEN = "0x000000000000000000000000000000000000c1c3"

failures = 0


def check(label, condition, detail=""):
    global failures
    print(f"  {'OK ' if condition else 'FALLO'} {label}{f'  ({detail})' if detail else ''}")
    failures += 0 if condition else 1


chain = EcoChainGateway.from_env(sys.argv[1] if len(sys.argv) > 1 else None)
print("Red:", chain.health())
product = f"https://id.ecochain.local/dpp/smoke-{uuid.uuid4()}"
print("Envase de prueba:", product)

print("Entidades")
account = chain.account_of(HACENDADO)
check("Hacendado tiene cuenta", account is not None, account)

print("Anclaje (anchorDppSigned)")
r = chain.anchor(product, 1, JWT, HACENDADO, "DPP_ISSUED")
check("DPP_ISSUED como Hacendado → CONFIRMED", r.status == "CONFIRMED", f"{r.tx_hash} bloque {r.block}")
again = chain.anchor(product, 1, JWT, HACENDADO, "DPP_ISSUED")
check("reintento → CONFIRMED con el mismo tx_hash", again.status == "CONFIRMED" and again.tx_hash == r.tx_hash)
check("anchor_matches → True", chain.anchor_matches(product, 1, JWT) is True)
check("anchor_matches de una versión sin anclar → None", chain.anchor_matches(product, 9, JWT) is None)
bad = chain.anchor(product, 2, JWT, HACENDADO, "SHIPPED", issuer_address=CALJORDI_ISSUER)
check("JWT que no firmó ese emisor → FAILED", bad.status == "FAILED", bad.reason)
nobody = chain.anchor(product, 2, JWT, "did:web:api.ecochain.local:v1:entities:no-existe", "SHIPPED")
check("entidad sin cuenta on-chain → FAILED", nobody.status == "FAILED", nobody.reason)
pending = chain.anchor(product, 2, JWT, HACENDADO, "SHIPPED", wait=False)
check("wait=False → PENDING con tx_hash", pending.status == "PENDING" and pending.tx_hash is not None)
done = chain.confirm(pending.tx_hash)
check("confirm(tx_hash) → CONFIRMED", done.status == "CONFIRMED", f"bloque {done.block}")
steps = chain.get_steps(product)
check("get_steps → DPP_ISSUED, SHIPPED", [s["stepType"] for s in steps] == ["DPP_ISSUED", "SHIPPED"])

print("Reciclaje (recordRecycling)")
before = chain.balance_of(CITIZEN)
r = chain.record_recycling(product, CITIZEN, 10)
check("recompensa → CONFIRMED", r.status == "CONFIRMED", r.tx_hash)
check("saldo +10 ECO", chain.balance_of(CITIZEN) == before + 10, f"{before} → {chain.balance_of(CITIZEN)}")
again = chain.record_recycling(product, CITIZEN, 10)
check("segundo reciclaje → FAILED 'already recycled' con el tx original",
      again.status == "FAILED" and again.reason == "already recycled" and again.tx_hash == r.tx_hash)
check("is_recycled → True", chain.is_recycled(product))

print("Alta y baja de una entidad nueva (cuenta de reserva)")
did = f"did:web:api.ecochain.local:v1:entities:{uuid.uuid4()}"
new_account = chain.register_entity(did, HACENDADO_ISSUER)
check("register_entity → cuenta asignada", chain.account_of(did) == new_account, new_account)
check("register_entity otra vez → la misma cuenta", chain.register_entity(did) == new_account)
chain.deactivate_entity(did)
check("deactivate_entity → sin cuenta (queda libre)", chain.account_of(did) is None)

print("Ciclo de vida de la demo: los JWT de ejemplo de PT2, cada uno anclado por quien lo firma")
EXAMPLES = REPO / "pt2-dpp-api" / "examples"
CALJORDI = "did:web:api.ecochain.local:v1:entities:31c3ba83-5a6c-4083-9a37-d9a60bd266ed"
PLATFORM = "did:web:api.ecochain.local:v1:platform"
lifecycle = [("dpp-example.vc.jwt", HACENDADO, "DPP_ISSUED"), ("dte-shipped-example.vc.jwt", HACENDADO, "SHIPPED"),
             ("dte-received-example.vc.jwt", CALJORDI, "RECEIVED"), ("dte-sold-example.vc.jwt", CALJORDI, "SOLD"),
             ("dte-recycled-example.vc.jwt", PLATFORM, "RECYCLED")]
product = f"https://id.ecochain.local/dpp/smoke-ciclo-{uuid.uuid4()}"
for version, (file, did, step) in enumerate(lifecycle, start=1):
    r = chain.anchor(product, version, (EXAMPLES / file).read_text().strip(), did, step)
    check(f"v{version} {step:<10} ({did.rsplit(':', 1)[-1][:9]}) → CONFIRMED", r.status == "CONFIRMED", r.reason or r.tx_hash)
check("historial completo en orden", [s["stepType"] for s in chain.get_steps(product)] == [s for _, _, s in lifecycle])
r = chain.record_recycling(product, CITIZEN, 5)
check("recompensa del envase reciclado → CONFIRMED", r.status == "CONFIRMED", r.tx_hash)

print("\nTodo correcto" if not failures else f"\n{failures} comprobaciones fallidas")
sys.exit(1 if failures else 0)
