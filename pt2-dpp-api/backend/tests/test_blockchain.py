"""Integración con la blockchain de PT5 (app/blockchain.py): la cola chain_jobs y su procesado.

Con un gateway falso (misma interfaz que vendor/pt5/ecochain_gateway.py): el CI no tiene blockchain.
La prueba contra la red real de PT5 está en backend/README.md («Blockchain»).
"""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from app import blockchain
from app.db import engine
from app.security.credentials import dpp_vc
from test_entities_dpp import ADMIN, DEMO_DID, DEMO_DPP_ID, DEMO_KEY, V1_JWT, V2_JWT, entity_body, post_dpp, post_version
from test_recycling import (POINT_ID, citizen, deposit_body, new_dpp, open_session,  # noqa: F401
                            post_deposit, world)
from test_supply_chain import SHOP_ID, advance, chain, history  # noqa: F401

gateway_module = blockchain.gateway_module()
TxResult, ChainUnavailable = gateway_module.TxResult, gateway_module.ChainUnavailable
DEMO_ADDRESS = dpp_vc.eth_address(DEMO_KEY.public_key()).lower()
WALLET = "0x00000000000000000000000000000000000c1c3a"


class FakeGateway:
    """Como el de PT5: idempotente, FAILED con motivo si el contrato rechaza, ChainUnavailable sin red."""

    def __init__(self):
        self.down = False
        self.anchor_result = None          # para forzar una respuesta del contrato
        self.calls: list[tuple] = []
        self.anchors: dict[tuple, tuple] = {}   # (productId, etapa) → (jwt, tx)
        self.recycled: dict[str, str] = {}      # productId → tx
        self.balances: dict[str, int] = {}
        self.accounts: dict[str, str] = {}
        self._n = 0

    def _tx(self) -> str:
        self._n += 1
        return f"0x{self._n:064x}"

    def _net(self):
        if self.down:
            raise ChainUnavailable("nodo parado")

    def register_entity(self, did, issuer_address=None):
        self._net()
        self.calls.append(("register", did, issuer_address))
        return self.accounts.setdefault(did, f"0x{len(self.accounts) + 1:040x}")

    def deactivate_entity(self, did, issuer_address=None):
        self._net()
        self.calls.append(("deactivate", did, issuer_address))
        self.accounts.pop(did, None)

    def anchor(self, product_id, version, jwt, did, step, issuer_address=None, wait=True):
        self._net()
        self.calls.append(("anchor", product_id, version, did, step, issuer_address))
        if self.anchor_result:
            return self.anchor_result
        if (product_id, version) in self.anchors:
            old_jwt, tx = self.anchors[(product_id, version)]
            return TxResult("CONFIRMED", tx) if old_jwt == jwt else TxResult("FAILED", reason="already anchored")
        tx = self._tx()
        self.anchors[(product_id, version)] = (jwt, tx)
        return TxResult("CONFIRMED", tx)

    def record_recycling(self, product_id, citizen, amount, wait=True):
        self._net()
        self.calls.append(("recycle", product_id, citizen, amount))
        if product_id in self.recycled:
            return TxResult("FAILED", self.recycled[product_id], None, "already recycled")
        self.recycled[product_id] = tx = self._tx()
        self.balances[citizen] = self.balances.get(citizen, 0) + amount
        return TxResult("CONFIRMED", tx)

    def anchor_matches(self, product_id, version, jwt):
        self._net()
        anchored = self.anchors.get((product_id, version))
        return None if anchored is None else anchored[0] == jwt

    def balance_of(self, address):
        self._net()
        return self.balances.get(address, 0)


@pytest.fixture
def fake():
    gateway = FakeGateway()
    blockchain.set_gateway(gateway)
    yield gateway
    blockchain.set_gateway(None)


def jobs(db) -> list[tuple]:
    with db.connect() as conn:
        return [tuple(row) for row in conn.execute(text(
            "SELECT kind::text, step, step_type, status::text FROM chain_jobs ORDER BY job_id"))]


def job_detail(db, kind="ANCHOR"):
    with db.connect() as conn:
        return conn.execute(text("SELECT status::text AS status, attempts, last_error, tx_hash FROM chain_jobs "
                                 "WHERE kind = CAST(:kind AS chain_job_kind) ORDER BY job_id DESC LIMIT 1"),
                            {"kind": kind}).one()


def give_wallet(db, user_id, wallet=WALLET):
    with db.begin() as conn:
        conn.execute(text("UPDATE users SET wallet_address = :w WHERE user_id = CAST(:id AS uuid)"),
                     {"w": wallet, "id": user_id})


def dpp_id(product_id: str) -> str:
    return product_id.rsplit("/", 1)[1]


def recycle(client, citizen, packaging="PET_BOTTLE_CLEAR", category="plastic"):  # noqa: F811
    product_id = new_dpp(client, packaging)
    open_session(client, citizen)
    r = post_deposit(client, deposit_body(product_id, category))
    assert r.json()["result"] == "ACCEPTED", r.text
    return product_id, r.json()["depositId"]


# --- La copia del gateway ---------------------------------------------------------------------

def test_vendored_gateway_is_in_sync():
    """vendor/pt5 es una copia sin cambios de pt5-blockchain/ (vendor/pt5/LEEME.md)."""
    repo = Path(__file__).resolve().parents[3]
    pairs = [("clients/python/ecochain_gateway.py", "ecochain_gateway.py"),
             ("abi/EcoChainRegistry.json", "EcoChainRegistry.json")]
    if not (repo / "pt5-blockchain").is_dir():
        pytest.skip("sin pt5-blockchain/ al lado (p. ej. dentro de la imagen)")
    for original, copy in pairs:
        assert (repo / "pt5-blockchain" / original).read_bytes() == (blockchain.VENDOR / copy).read_bytes(), (
            f"vendor/pt5/{copy} no coincide con pt5-blockchain/{original}: vuelve a copiarlo")


# --- Sin blockchain configurada: como antes ---------------------------------------------------

def test_without_blockchain_jobs_wait_in_pending(client, world):
    product_id = new_dpp(client)
    assert blockchain.process_pending() == 0  # no hay gateway: no se envía nada
    assert jobs(world) == [("ANCHOR", 1, "DPP_ISSUED", "PENDING")]
    assert client.get(f"/v1/dpp/{dpp_id(product_id)}").json()["anchorTxHash"] is None


def test_without_blockchain_on_chain_fields_are_null(client, citizen):  # noqa: F811
    give_wallet(engine, citizen["id"])
    assert client.get("/v1/users/me", headers=citizen["headers"]).json()["tokenBalance"] is None


@pytest.fixture
def half_configured(monkeypatch):
    """Como VM2 el 16/11: dirección del contrato y RPC, pero sin ECOCHAIN_ADMIN_KEY ni PLATFORM_KEY."""
    monkeypatch.setattr(gateway_module, "DEFAULT_ENV_FILE", Path("/no/existe/api.env"))  # ni el api.env local
    for name in ("ECOCHAIN_ENV_FILE", "ECOCHAIN_ADMIN_KEY", "ECOCHAIN_PLATFORM_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ECOCHAIN_RPC_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ECOCHAIN_CHAIN_ID", "202611")
    monkeypatch.setenv("ECOCHAIN_CONTRACT_ADDRESS", "0x" + "11" * 20)
    blockchain.set_gateway(None)
    yield
    blockchain.set_gateway(None)


def test_incomplete_blockchain_config_is_like_no_blockchain(client, citizen, half_configured, caplog):  # noqa: F811
    """Sin las claves la API no da 500: /users/me y /verify responden con null y la cola espera."""
    give_wallet(engine, citizen["id"])
    product_id = new_dpp(client)
    with caplog.at_level("ERROR", logger="ecochain.blockchain"):
        r = client.get("/v1/users/me", headers=citizen["headers"])
        assert r.status_code == 200 and r.json()["tokenBalance"] is None
        r = client.post(f"/v1/dpp/{dpp_id(product_id)}/verify", headers=ADMIN)
        assert r.status_code == 200 and r.json()["checks"]["onChainAnchorMatches"] is None
        assert blockchain.process_pending() == 0
    assert ("ANCHOR", 1, "DPP_ISSUED", "PENDING") in jobs(engine)
    errors = [rec.getMessage() for rec in caplog.records]
    assert len(errors) == 1 and "ECOCHAIN_ADMIN_KEY" in errors[0]  # avisa una vez, no en cada petición


# --- Anclaje: DPP, versiones y eventos --------------------------------------------------------

def test_new_dpp_is_anchored_as_stage_1_by_its_manufacturer(client, world, fake):
    product_id = new_dpp(client)
    assert blockchain.process_pending(fake) == 1

    assert jobs(world) == [("ANCHOR", 1, "DPP_ISSUED", "CONFIRMED")]
    assert fake.calls == [("anchor", product_id, 1, DEMO_DID, "DPP_ISSUED", DEMO_ADDRESS)]
    tx = fake.anchors[(product_id, 1)][1]
    assert client.get(f"/v1/dpp/{dpp_id(product_id)}").json()["anchorTxHash"] == tx
    assert client.get(f"/v1/dpp/{dpp_id(product_id)}/versions").json()[0]["anchorTxHash"] == tx


def test_versions_and_events_are_consecutive_stages(client, chain, fake):  # noqa: F811
    post_dpp(client, V1_JWT)
    assert post_version(client, DEMO_DPP_ID, V2_JWT).status_code == 201
    product_id = f"https://id.ecochain.local/dpp/{DEMO_DPP_ID}"
    advance(client, product_id, "SHIPPED", "RECEIVED", "SOLD")
    blockchain.process_pending(fake)

    assert jobs(chain) == [("ANCHOR", 1, "DPP_ISSUED", "CONFIRMED"), ("ANCHOR", 2, "DPP_VERSION", "CONFIRMED"),
                           ("ANCHOR", 3, "SHIPPED", "CONFIRMED"), ("ANCHOR", 4, "RECEIVED", "CONFIRMED"),
                           ("ANCHOR", 5, "SOLD", "CONFIRMED")]
    # Cada etapa la firma quien la emitió: la tienda, sus eventos
    shop_did = dpp_vc.did_for_entity(SHOP_ID)
    assert [call[3] for call in fake.calls] == [DEMO_DID, DEMO_DID, DEMO_DID, shop_did, shop_did]
    assert all(event["txHash"] for event in history(client, product_id))


def test_contract_rejection_is_failed_and_does_not_block_the_queue(client, world, fake):
    first = new_dpp(client)
    second = new_dpp(client)
    fake.anchor_result = TxResult("FAILED", reason="untrusted signer")
    blockchain.process_pending(fake)

    assert [job[3] for job in jobs(world)] == ["FAILED", "FAILED"]  # los dos se intentan
    assert job_detail(world).last_error == "untrusted signer"
    fake.anchor_result = None
    assert blockchain.process_pending(fake) == 0  # FAILED es definitivo: no se reintenta
    assert client.get(f"/v1/dpp/{dpp_id(first)}").json()["anchorTxHash"] is None
    assert client.get(f"/v1/dpp/{dpp_id(second)}").json()["anchorTxHash"] is None


def test_network_down_keeps_pending_and_retries_in_order(client, world, fake):
    product_id = new_dpp(client)
    fake.down = True
    assert blockchain.process_pending(fake) == 0
    job = job_detail(world)
    assert job.status == "PENDING" and job.attempts == 1 and "nodo parado" in job.last_error

    fake.down = False
    assert blockchain.process_pending(fake) == 1
    assert job_detail(world).status == "CONFIRMED"
    assert client.get(f"/v1/dpp/{dpp_id(product_id)}").json()["anchorTxHash"] is not None


def test_anchor_already_on_chain_is_confirmed_with_the_original_tx(client, world, fake):
    """La API se paró después de enviar y antes de guardar: el gateway devuelve el tx original."""
    product_id = new_dpp(client)
    jwt = client.get(f"/v1/dpp/{dpp_id(product_id)}", headers={"Accept": "application/vc+jwt"}).text
    fake.anchors[(product_id, 1)] = (jwt, original := "0x" + "ab" * 32)
    blockchain.process_pending(fake)
    assert job_detail(world).status == "CONFIRMED"
    assert client.get(f"/v1/dpp/{dpp_id(product_id)}").json()["anchorTxHash"] == original


def test_stage_anchored_with_another_jwt_is_failed(client, world, fake):
    product_id = new_dpp(client)
    fake.anchors[(product_id, 1)] = (V1_JWT, "0x" + "ab" * 32)  # otra credencial en esa etapa
    blockchain.process_pending(fake)
    assert job_detail(world).status == "FAILED" and job_detail(world).last_error == "already anchored"


# --- Reciclaje: DTE de la plataforma y recompensa ---------------------------------------------

def test_accepted_deposit_anchors_the_dte_and_rewards_the_wallet(client, citizen, fake):  # noqa: F811
    give_wallet(engine, citizen["id"])
    product_id, deposit_id = recycle(client, citizen, "BATTERY", "battery")
    deposit = client.get(f"/v1/recycling/deposits/{deposit_id}", headers=citizen["headers"]).json()
    assert deposit["reward"] == {"status": "PENDING", "amount": "20", "txHash": None}

    blockchain.process_pending(fake)

    assert [(kind, step_type, status) for kind, _, step_type, status in jobs(engine)] == [
        ("ANCHOR", "DPP_ISSUED", "CONFIRMED"), ("ANCHOR", "RECYCLED", "CONFIRMED"),
        ("RECORD_RECYCLING", None, "CONFIRMED")]
    # El DTE de reciclaje lo firma la plataforma (el gateway busca su dirección de confianza)
    assert fake.calls[1] == ("anchor", product_id, 2, blockchain.PLATFORM_DID, "RECYCLED", None)
    assert fake.calls[2] == ("recycle", product_id, WALLET, 20)
    deposit = client.get(f"/v1/recycling/deposits/{deposit_id}", headers=citizen["headers"]).json()
    assert deposit["reward"] == {"status": "CONFIRMED", "amount": "20", "txHash": fake.recycled[product_id]}
    assert client.get("/v1/users/me", headers=citizen["headers"]).json()["tokenBalance"] == "20"


def test_rejected_deposit_sends_nothing_to_the_chain(client, citizen, fake):  # noqa: F811
    product_id = new_dpp(client)
    open_session(client, citizen)
    assert post_deposit(client, deposit_body(product_id, "glass")).json()["result"] == "REJECTED"
    assert [job[0:3] for job in jobs(engine)] == [("ANCHOR", 1, "DPP_ISSUED")]


def test_citizen_without_wallet_reward_failed(client, citizen, fake):  # noqa: F811
    _, deposit_id = recycle(client, citizen)
    blockchain.process_pending(fake)
    job = job_detail(engine, "RECORD_RECYCLING")
    assert job.status == "FAILED" and job.last_error == "el ciudadano no tiene wallet"
    reward = client.get(f"/v1/recycling/deposits/{deposit_id}", headers=citizen["headers"]).json()["reward"]
    assert reward["status"] == "FAILED"


def test_reward_already_on_chain_is_confirmed_with_the_original_tx(client, citizen, fake):  # noqa: F811
    """El envío llegó a la cadena pero la API se paró antes de guardarlo: no se paga dos veces."""
    give_wallet(engine, citizen["id"])
    product_id, deposit_id = recycle(client, citizen)
    fake.recycled[product_id] = original = "0x" + "cd" * 32
    blockchain.process_pending(fake)
    reward = client.get(f"/v1/recycling/deposits/{deposit_id}", headers=citizen["headers"]).json()["reward"]
    assert reward == {"status": "CONFIRMED", "amount": "5", "txHash": original}
    assert fake.balances == {}  # no se ha acuñado nada nuevo


# --- Entidades: alta, baja y reactivación on-chain --------------------------------------------

def chain_account(db, entity_id):
    with db.connect() as conn:
        return conn.execute(text("SELECT chain_account FROM entities WHERE entity_id = CAST(:id AS uuid)"),
                            {"id": entity_id}).scalar_one()


def test_entity_lifecycle_on_chain(client, db, fake):
    entity = client.post("/v1/entities", headers=ADMIN, json=entity_body()).json()
    blockchain.process_pending(fake)
    assert fake.calls == [("register", entity["did"], entity["ethAddress"])]
    assert chain_account(db, entity["entityId"]) == fake.accounts[entity["did"]]

    client.patch(f"/v1/entities/{entity['entityId']}", headers=ADMIN, json={"active": False})
    blockchain.process_pending(fake)
    assert fake.calls[-1] == ("deactivate", entity["did"], entity["ethAddress"])
    assert chain_account(db, entity["entityId"]) is None

    client.patch(f"/v1/entities/{entity['entityId']}", headers=ADMIN, json={"active": True})
    blockchain.process_pending(fake)
    assert fake.calls[-1][0] == "register" and chain_account(db, entity["entityId"]) is not None


def test_changes_that_do_not_touch_the_chain_enqueue_nothing(client, db, fake):
    entity = client.post("/v1/entities", headers=ADMIN, json=entity_body()).json()
    client.patch(f"/v1/entities/{entity['entityId']}", headers=ADMIN, json={"name": "Otro nombre"})
    client.patch(f"/v1/entities/{entity['entityId']}", headers=ADMIN, json={"active": True})  # ya lo estaba
    assert [job[0] for job in jobs(db)] == ["REGISTER_ENTITY"]


# --- Lecturas en vivo ---------------------------------------------------------------------------

def test_verify_compares_with_the_anchor_on_chain(client, world, fake):
    product_id = new_dpp(client)
    verify = f"/v1/dpp/{dpp_id(product_id)}/verify"
    assert client.post(verify, headers=ADMIN).json()["checks"]["onChainAnchorMatches"] is None  # aún no

    blockchain.process_pending(fake)
    assert client.post(verify, headers=ADMIN).json()["checks"]["onChainAnchorMatches"] is True

    fake.anchors[(product_id, 1)] = ("otro.jwt.cualquiera", "0x0")  # lo anclado no es este JWT
    assert client.post(verify, headers=ADMIN).json()["checks"]["onChainAnchorMatches"] is False

    fake.down = True  # sin red, la verificación no falla: null
    r = client.post(verify, headers=ADMIN)
    assert r.status_code == 200 and r.json()["checks"]["onChainAnchorMatches"] is None
