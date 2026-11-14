"""EcoChainGateway: cliente Python del contrato EcoChainRegistry (PT5) para la API (PT2).

Es el `BlockchainGateway` de pt2-dpp-api/docs/interfaces.md §2: el resto de la API no toca web3.
Calcula dppKey, companyId, credentialDigest, signingHash y v/r/s a partir del productId, el DID y el
JWT; elige la cuenta de la empresa que firma, envía la transacción con gasPrice 0 y traduce el
resultado a los estados de la API (PENDING / CONFIRMED / FAILED).

    from ecochain_gateway import get_gateway
    chain = get_gateway()                              # se configura solo (network/data/api.env)
    r = chain.anchor(product_id, 1, jwt, entity_did, "DPP_ISSUED")
    r = chain.record_recycling(product_id, citizen_wallet, 10)
    r.status, r.tx_hash, r.reason                      # "CONFIRMED", "0x...", None

Reglas:
  - Las escrituras NO lanzan excepción si el contrato las rechaza: devuelven FAILED con `reason`
    (el texto del contrato: "already anchored", "untrusted signer", "company mismatch"...).
  - Si la red no responde lanzan ChainUnavailable: la API deja el estado en PENDING y reintenta.
  - wait=False envía y devuelve PENDING con tx_hash enseguida; confirm(tx_hash) da el estado final.

Dependencias: web3 (probado con web3 8.0.0, compatible con eth-utils 6.0.0 de la API).
"""
from __future__ import annotations

import base64
import functools
import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from eth_keys import keys as eth_keys
from eth_utils import keccak, to_checksum_address
from web3 import Web3
from web3.exceptions import (ContractCustomError, ContractLogicError, ProviderConnectionError, TimeExhausted,
                             TransactionNotFound)

# Catálogo de etapas acordado con PT2 (interfaces.md §2.5)
STEP_TYPES = ("DPP_ISSUED", "DPP_VERSION", "SHIPPED", "RECEIVED", "SOLD", "REUSED", "RECYCLED")
SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
ZERO32 = b"\0" * 32
# Lo deja `pt5-blockchain/ecochain.sh up`; relativo a este fichero (clients/python/ → network/data/)
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / "network" / "data" / "api.env"


class ChainUnavailable(Exception):
    """El nodo no responde o no es nuestra red: reintentar más tarde (el estado sigue en PENDING)."""


@dataclass
class TxResult:
    status: str                    # "PENDING" | "CONFIRMED" | "FAILED" (= reward_status de la API)
    tx_hash: str | None = None     # "0x..." (si ya estaba hecho, el de la transacción original)
    block: int | None = None
    reason: str | None = None      # motivo si FAILED


def _network(method):
    """Fallos de conexión (nodo caído, timeout) → ChainUnavailable, en lecturas y escrituras."""
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (OSError, ProviderConnectionError) as e:  # requests.RequestException es un OSError
            raise ChainUnavailable(f"sin conexión con el nodo: {e}") from e
    return wrapper


# --- Identificadores (interfaces.md §2.1) ---------------------------------------------------------

def dpp_key(product_id: str) -> bytes:
    """keccak256(productId), con productId = URL del QR tal cual."""
    return keccak(text=product_id)


def company_id(did: str) -> bytes:
    """keccak256(DID de la entidad o de la plataforma)."""
    return keccak(text=did)


def step_type(name: str) -> bytes:
    """"SHIPPED" → bytes32 (ASCII rellenado con ceros, = ethers.encodeBytes32String)."""
    if name not in STEP_TYPES:
        raise ValueError(f"stepType desconocido: {name} (válidos: {', '.join(STEP_TYPES)})")
    return name.encode().ljust(32, b"\0")


def _b64u_dec(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def credential_digest(jwt: str) -> bytes:
    """sha256 del JWT exacto (el mismo de dpp_credentials.credential_digest)."""
    return hashlib.sha256(jwt.encode()).digest()


def jwt_signature(jwt: str) -> tuple[bytes, list[tuple[int, bytes, bytes, str]]]:
    """signingHash = sha256(cabecera.payload) y las dos (v, r, s, firmante) posibles de su firma ES256K."""
    header, payload, signature = jwt.split(".")
    signing_hash = hashlib.sha256(f"{header}.{payload}".encode()).digest()
    raw = _b64u_dec(signature)
    if len(raw) != 64:
        raise ValueError("la firma del JWT no es ES256K (r||s, 64 bytes)")
    r, s = int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
    if s > SECP256K1_N // 2:
        raise ValueError("firma con S alto (no canónica): ecrecover daría otro firmante")
    options = []
    for recovery_id in (0, 1):
        try:
            pub = eth_keys.Signature(vrs=(recovery_id, r, s)).recover_public_key_from_msg_hash(signing_hash)
        except Exception:  # noqa: BLE001 - ese v no recupera ninguna clave
            continue
        options.append((recovery_id + 27, raw[:32], raw[32:], pub.to_checksum_address()))
    return signing_hash, options


# --- Gateway ----------------------------------------------------------------------------------------

class EcoChainGateway:
    def __init__(self, rpc_url: str | list[str], chain_id: int, contract_address: str, admin_key: str,
                 platform_key: str, relayer_keys: list[str] | tuple[str, ...] = (),
                 abi: list | None = None, timeout: int = 30, platform_issuer: str | None = None):
        # Varias URL (lista o "url1,url2"): se usa la primera que responde. Así el mismo api.env vale
        # para la API en el host (127.0.0.1) y en un contenedor de la red de Docker (rpcnode).
        urls = rpc_url.split(",") if isinstance(rpc_url, str) else list(rpc_url)
        self.rpc_urls = [u.strip() for u in urls if u.strip()]
        self.chain_id, self.timeout = int(chain_id), timeout
        self._abi = abi or _load_abi()
        self._address = to_checksum_address(contract_address)
        self._use(self.rpc_urls[0])
        acct = self.w3.eth.account
        self.admin = acct.from_key(admin_key)
        self.platform = acct.from_key(platform_key)
        self.relayers = [acct.from_key(k) for k in relayer_keys]
        # Dirección de firma de la plataforma: se registra sola como emisor la primera vez que se escribe
        self.platform_issuer = to_checksum_address(platform_issuer) if platform_issuer else None
        self._locks: dict[str, threading.Lock] = {}
        self._company_cache: dict[str, bytes] = {}
        self._checked = False
        # Errores propios de OpenZeppelin (AccessControlUnauthorizedAccount...) por su selector
        self._errors = {
            "0x" + keccak(text=f"{e['name']}({','.join(i['type'] for i in e['inputs'])})")[:4].hex(): e["name"]
            for e in self.contract.abi if e.get("type") == "error"
        }

    @classmethod
    def from_env(cls, env_file: str | os.PathLike | None = None) -> "EcoChainGateway":
        """Configuración sin tocar nada: variables ECOCHAIN_* del entorno y, para lo que falte, el fichero
        env_file, ECOCHAIN_ENV_FILE o el api.env que deja `ecochain.sh up` (pt5-blockchain/network/data/).

        Si está PLATFORM_PRIVATE_JWK (la de la API), su dirección se registra sola como emisor de confianza.
        """
        env = dict(os.environ)
        candidates = [env_file, env.get("ECOCHAIN_ENV_FILE"), DEFAULT_ENV_FILE]
        # En un contenedor el api.env puede estar montado sin permiso de lectura: entonces llegan las variables
        file = next((Path(c) for c in candidates if c and Path(c).is_file() and os.access(c, os.R_OK)), None)
        if file:
            for line in file.read_text().splitlines():
                if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env.setdefault(k.strip(), v.strip())
        if "ECOCHAIN_CONTRACT_ADDRESS" not in env:
            raise ChainUnavailable("sin configuración de la blockchain: ejecuta pt5-blockchain/ecochain.sh up "
                                   f"(crea {DEFAULT_ENV_FILE}) o define las variables ECOCHAIN_*")
        relayers = [k for k in env.get("ECOCHAIN_RELAYER_KEYS", "").split(",") if k.strip()]
        abi = json.loads(Path(env["ECOCHAIN_ABI_PATH"]).read_text()) if env.get("ECOCHAIN_ABI_PATH") else None
        return cls(env["ECOCHAIN_RPC_URL"], int(env["ECOCHAIN_CHAIN_ID"]), env["ECOCHAIN_CONTRACT_ADDRESS"],
                   env["ECOCHAIN_ADMIN_KEY"], env["ECOCHAIN_PLATFORM_KEY"], relayers,
                   abi=abi["abi"] if isinstance(abi, dict) else abi,
                   platform_issuer=_jwk_address(env.get("PLATFORM_PRIVATE_JWK")))

    # --- Estado de la red ---------------------------------------------------------------------------

    def _use(self, url: str) -> None:
        self.rpc_url = url
        self.w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 10}))
        self.contract = self.w3.eth.contract(address=self._address, abi=self._abi)

    def health(self) -> dict:
        """chainId, último bloque y si el contrato existe. Lanza ChainUnavailable si algo no cuadra."""
        errors = []
        for url in [self.rpc_url, *[u for u in self.rpc_urls if u != self.rpc_url]]:
            try:
                self._use(url)
                chain_id, block = self.w3.eth.chain_id, self.w3.eth.block_number
                has_code = len(self.w3.eth.get_code(self.contract.address)) > 0
                break
            except Exception as e:  # noqa: BLE001 - cualquier fallo de red: probar la siguiente URL
                errors.append(f"{url}: {e.__class__.__name__}")
        else:
            raise ChainUnavailable(f"sin conexión con el nodo ({'; '.join(errors)}). ¿Está la red en marcha? "
                                   "pt5-blockchain/ecochain.sh up")
        if chain_id != self.chain_id:
            raise ChainUnavailable(f"chainId {chain_id} != {self.chain_id}: red equivocada")
        if not has_code:
            raise ChainUnavailable(f"no hay contrato en {self.contract.address}: la red se ha borrado; "
                                   "ejecuta pt5-blockchain/ecochain.sh up (redespliega y actualiza api.env)")
        self._checked = True
        return {"chainId": chain_id, "block": block, "contract": self.contract.address}

    # --- Entidades (alta, baja y emisores; cuenta admin) --------------------------------------------

    @_network
    def account_of(self, did: str) -> str | None:
        """Cuenta de transacciones (chain_account, en minúsculas) registrada para ese DID, o None."""
        account = self._account_for(company_id(did))
        return account.address.lower() if account else None

    @_network
    def register_entity(self, did: str, issuer_address: str | None = None) -> str:
        """Alta on-chain: asigna una cuenta libre (setCompany) y registra su clave de firma (setIssuer).

        Idempotente: si el DID ya tiene cuenta, la devuelve. Devuelve chain_account en minúsculas.
        Lanza RuntimeError si no quedan cuentas libres o el contrato lo rechaza.
        """
        cid = company_id(did)
        account = self._account_for(cid)
        if account is None:
            free = [a for a in self.relayers if self._company_of(a.address) == ZERO32]
            if not free:
                raise RuntimeError("no quedan cuentas de empresa libres (spareAccounts en config/entities.json)")
            account = free[0]
            self._must(self._send(self.admin, self.contract.functions.setCompany(cid, account.address, True)))
            self._company_cache[account.address] = cid
        if issuer_address:
            self.set_issuer(issuer_address, True)
        return account.address.lower()

    @_network
    def deactivate_entity(self, did: str, issuer_address: str | None = None) -> None:
        """Baja on-chain: setCompany(..., false) y setIssuer(issuer, false). La cuenta queda libre."""
        cid = company_id(did)
        account = self._account_for(cid)
        if account is not None:
            self._must(self._send(self.admin, self.contract.functions.setCompany(cid, account.address, False)))
            self._company_cache[account.address] = ZERO32
        if issuer_address:
            self.set_issuer(issuer_address, False)

    @_network
    def set_issuer(self, address: str, trusted: bool = True) -> None:
        """Emisor de confianza para anchor (p. ej. la dirección de PLATFORM_PRIVATE_JWK al arrancar)."""
        address = to_checksum_address(address)
        if self.contract.functions.trustedIssuers(address).call() != trusted:
            self._must(self._send(self.admin, self.contract.functions.setIssuer(address, trusted)))

    # --- Escrituras -----------------------------------------------------------------------------------

    @_network
    def anchor(self, product_id: str, version: int, jwt: str, did: str, step: str,
               issuer_address: str | None = None, wait: bool = True) -> TxResult:
        """Ancla una etapa con la firma del JWT (anchorDppSigned).

        version: contador de etapas del envase (1, 2...). did: entidad que firma el JWT (la plataforma
        en el DTE de reciclaje). issuer_address: su eth_address; si se omite se usa el firmante que el
        contrato tenga como emisor de confianza. Reintentar algo ya anclado con el mismo JWT devuelve
        CONFIRMED con el tx_hash original.
        """
        key, digest = dpp_key(product_id), credential_digest(jwt)
        current = self.contract.functions.getAnchor(key, version).call()
        if current != ZERO32:
            if current == digest:
                return TxResult("CONFIRMED", *self._find_anchor_tx(key, version))
            return TxResult("FAILED", reason="already anchored (con otro JWT)")
        account = self._account_for(company_id(did))
        if account is None:
            return TxResult("FAILED", reason=f"company not registered: {did}")
        signing_hash, options = jwt_signature(jwt)
        if issuer_address:
            wanted = to_checksum_address(issuer_address)
            options = [o for o in options if o[3] == wanted]
        else:
            options = [o for o in options if self.contract.functions.trustedIssuers(o[3]).call()]
        if not options:
            return TxResult("FAILED", reason="untrusted signer")
        v, r, s, _ = options[0]
        fn = self.contract.functions.anchorDppSigned(key, version, digest, company_id(did), step_type(step),
                                                     signing_hash, v, r, s)
        return self._send(account, fn, wait)

    @_network
    def record_recycling(self, product_id: str, citizen: str, amount: int, wait: bool = True) -> TxResult:
        """Marca el envase como reciclado y acuña `amount` ECO a la wallet del ciudadano (cuenta platform).

        Si ya estaba reciclado devuelve FAILED "already recycled" con el tx_hash de la recompensa original.
        """
        key = dpp_key(product_id)
        if self.contract.functions.recycled(key).call():
            logs = self.contract.events.Recycled.get_logs(from_block=0, argument_filters={"dppKey": key})
            tx = logs[0]["transactionHash"].to_0x_hex() if logs else None
            return TxResult("FAILED", tx, logs[0]["blockNumber"] if logs else None, "already recycled")
        fn = self.contract.functions.recordRecycling(key, to_checksum_address(citizen), int(amount))
        return self._send(self.platform, fn, wait)

    def confirm(self, tx_hash: str, timeout: int | None = None) -> TxResult:
        """Estado final de una transacción enviada con wait=False (PENDING si aún no está en un bloque)."""
        try:
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout or self.timeout)
        except (TimeExhausted, TransactionNotFound):
            return TxResult("PENDING", tx_hash)
        except Exception as e:  # noqa: BLE001
            raise ChainUnavailable(str(e)) from e
        ok = receipt["status"] == 1
        return TxResult("CONFIRMED" if ok else "FAILED", tx_hash, receipt["blockNumber"], None if ok else "reverted")

    # --- Lecturas (gratis, sin transacción) -------------------------------------------------------------

    @_network
    def get_anchor(self, product_id: str, version: int) -> str | None:
        """credentialDigest anclado ("0x...") o None."""
        value = self.contract.functions.getAnchor(dpp_key(product_id), version).call()
        return None if value == ZERO32 else "0x" + value.hex()

    @_network
    def anchor_matches(self, product_id: str, version: int, jwt: str) -> bool | None:
        """onChainAnchorMatches: True/False si está anclado, None si aún no lo está."""
        value = self.contract.functions.getAnchor(dpp_key(product_id), version).call()
        return None if value == ZERO32 else value == credential_digest(jwt)

    @_network
    def get_steps(self, product_id: str) -> list[dict]:
        """Historial on-chain del envase, en orden de registro."""
        steps = self.contract.functions.getSteps(dpp_key(product_id)).call()
        return [{"version": st[0], "companyId": "0x" + st[1].hex(), "stepType": st[2].rstrip(b"\0").decode(),
                 "digest": "0x" + st[3].hex(), "recordedAt": st[4], "recordedBy": st[5]} for st in steps]

    @_network
    def is_recycled(self, product_id: str) -> bool:
        return self.contract.functions.recycled(dpp_key(product_id)).call()

    @_network
    def balance_of(self, address: str) -> int:
        """Saldo ECO (0 decimales) de una wallet: tokenBalance del perfil."""
        return self.contract.functions.balanceOf(to_checksum_address(address)).call()

    # --- Internos -----------------------------------------------------------------------------------

    def _company_of(self, address: str) -> bytes:
        if address not in self._company_cache:
            self._company_cache[address] = self.contract.functions.companyIdOf(address).call()
        return self._company_cache[address]

    def _account_for(self, cid: bytes):
        for account in (self.platform, *self.relayers):
            if self._company_of(account.address) == cid:
                return account
        return None

    def _find_anchor_tx(self, key: bytes, version: int) -> tuple[str | None, int | None]:
        for log in self.contract.events.DppAnchored.get_logs(from_block=0, argument_filters={"dppKey": key}):
            if log["args"]["version"] == version:
                return log["transactionHash"].to_0x_hex(), log["blockNumber"]
        return None, None

    def _reason(self, error: Exception) -> str:
        if isinstance(error, ContractCustomError):
            data = error.data if isinstance(error.data, str) else str(error.args[0])
            return self._errors.get(data[:10], data)
        message = getattr(error, "message", None) or str(error)
        # Besu: "Execution reverted (company mismatch)"; otros nodos: "execution reverted: company mismatch"
        match = re.search(r"execution reverted(?::\s*(.+)|\s*\((.+)\))", message, re.IGNORECASE)
        return (match.group(1) or match.group(2)).strip() if match and (match.group(1) or match.group(2)) else message

    def _send(self, account, fn, wait: bool = True) -> TxResult:
        if not self._checked:
            self.health()
            if self.platform_issuer:  # una sola vez: la firma de los DTE de reciclaje de la plataforma
                issuer, self.platform_issuer = self.platform_issuer, None
                if not self.contract.functions.trustedIssuers(issuer).call():
                    self._must(self._send(self.admin, self.contract.functions.setIssuer(issuer, True)))
        lock = self._locks.setdefault(account.address, threading.Lock())
        with lock:  # nonces en orden aunque la API atienda peticiones en paralelo
            try:
                tx = fn.build_transaction({  # estima el gas: si el contrato lo rechaza, falla aquí con el motivo
                    "from": account.address, "chainId": self.chain_id, "gasPrice": 0,
                    "nonce": self.w3.eth.get_transaction_count(account.address, "pending"),
                })
            except (ContractLogicError, ContractCustomError) as e:
                return TxResult("FAILED", reason=self._reason(e))
            except Exception as e:  # noqa: BLE001
                raise ChainUnavailable(str(e)) from e
            signed = account.sign_transaction(tx)
            try:
                tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction).to_0x_hex()
            except Exception as e:  # noqa: BLE001
                if "not authorized" in str(e):  # la cuenta no está en la allowlist de la red
                    return TxResult("FAILED", reason=f"account {account.address} not authorized by the network")
                raise ChainUnavailable(str(e)) from e
        return self.confirm(tx_hash) if wait else TxResult("PENDING", tx_hash)

    @staticmethod
    def _must(result: TxResult) -> TxResult:
        if result.status != "CONFIRMED":
            raise RuntimeError(f"transacción de administración {result.status}: {result.reason or result.tx_hash}")
        return result


def _jwk_address(jwk_json: str | None) -> str | None:
    """Dirección Ethereum de un JWK secp256k1 (PLATFORM_PRIVATE_JWK de la API), o None."""
    if not jwk_json or not jwk_json.strip():
        return None
    jwk = json.loads(jwk_json)
    return eth_keys.PublicKey(_b64u_dec(jwk["x"]).rjust(32, b"\0") + _b64u_dec(jwk["y"]).rjust(32, b"\0")).to_checksum_address()


_default: EcoChainGateway | None = None
_default_lock = threading.Lock()


def get_gateway() -> EcoChainGateway:
    """Gateway compartido por toda la API (se crea la primera vez con from_env())."""
    global _default
    with _default_lock:
        if _default is None:
            _default = EcoChainGateway.from_env()
        return _default


def _load_abi() -> list:
    """ABI junto a este fichero o en pt5-blockchain/abi/ (ECOCHAIN_ABI_PATH lo cambia)."""
    here = Path(__file__).resolve().parent
    for candidate in (here / "EcoChainRegistry.json", here.parent.parent / "abi" / "EcoChainRegistry.json"):
        if candidate.exists():
            data = json.loads(candidate.read_text())
            return data["abi"] if isinstance(data, dict) else data
    raise FileNotFoundError("no encuentro EcoChainRegistry.json: copia el ABI junto a ecochain_gateway.py "
                            "o define ECOCHAIN_ABI_PATH")
