"""Integración con la blockchain de PT5 (docs/interfaces.md §2).

Usa el gateway de Lucas (vendor/pt5/ecochain_gateway.py, copia sin cambios): el resto de la API no
toca web3. Funciona con el patrón *outbox*:

1. Cada endpoint que tiene algo que llevar a la cadena (alta de entidad, DPP, versión, evento,
   reciclaje) lo apunta en `chain_jobs` en la MISMA transacción que el dato, y responde enseguida.
   El estado sale como PENDING (`reward.status`, `anchorTxHash` y `txHash` todavía null).
2. Un hilo de fondo (start_worker) envía los trabajos en orden, uno a uno, y guarda el resultado:
   el tx_hash en la fila del dato y CONFIRMED o FAILED en el trabajo (y en `reward.status`).
3. Si la red no responde (ChainUnavailable), el trabajo sigue en PENDING y se reintenta cada
   CHAIN_RETRY_INTERVAL segundos. Nada se pierde ni se duplica: el gateway es idempotente (reintentar
   un anclaje ya hecho devuelve el tx original).

Así una blockchain lenta o caída nunca bloquea ni rompe la API, y la BD sigue siendo la fuente de
la verdad. Sin configuración de la blockchain (variables ECOCHAIN_*), todo queda en PENDING como antes
(es lo que pasa en los tests y en el CI): los trabajos se acumulan y se envían cuando se configure.

Lecturas en vivo (sin cola): `onChainAnchorMatches` en /verify y `tokenBalance` en /users/me. Si la
red no responde, devuelven null.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import config
from .db import SessionLocal

log = logging.getLogger("ecochain.blockchain")
VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "pt5"
PLATFORM_DID = "did:web:api.ecochain.local:v1:platform"

_gateway = None
_config_error: str | None = None  # configuración ECOCHAIN_* incompleta o mal formada (no se reintenta)
_gateway_lock = threading.Lock()
_process_lock = threading.Lock()
_wake = threading.Event()
_worker: threading.Thread | None = None


def enabled() -> bool:
    """¿Hay blockchain configurada? Con las variables de network/data/api.env de PT5 (el compose
    pt5-blockchain/network/api.compose.yml las pasa) o con ECOCHAIN_ENV_FILE apuntando a ese fichero."""
    return bool(os.getenv("ECOCHAIN_CONTRACT_ADDRESS") or os.getenv("ECOCHAIN_ENV_FILE"))


def gateway_module():
    """El módulo ecochain_gateway de PT5 (se importa solo si hace falta: necesita web3)."""
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    import ecochain_gateway
    return ecochain_gateway


def get_gateway():
    """El gateway compartido, o None si no hay blockchain configurada o aún no se puede crear.

    Si la configuración está incompleta o mal formada (p. ej. ECOCHAIN_CONTRACT_ADDRESS sin
    ECOCHAIN_ADMIN_KEY), la API sigue funcionando como sin blockchain: lo dice una vez en el log
    y no lo reintenta (las variables no cambian sin reiniciar). Nunca un 500 por esto.
    """
    global _gateway, _config_error
    if _gateway is None and _config_error is None and enabled():
        with _gateway_lock:
            if _gateway is None and _config_error is None:
                module = gateway_module()
                try:
                    _gateway = module.EcoChainGateway.from_env()
                except module.ChainUnavailable as e:
                    log.warning("Blockchain no disponible: %s", e)
                except Exception as e:  # noqa: BLE001 - KeyError, ValueError (clave o dirección mal)...
                    # Sin el valor: el mensaje de un KeyError es solo el nombre, pero el de otros errores
                    # podría incluir una clave privada.
                    detail = f"falta {e}" if isinstance(e, KeyError) else e.__class__.__name__
                    _config_error = f"configuración de la blockchain incompleta o no válida ({detail})"
                    log.error("%s: la API sigue sin blockchain (todo en PENDING). Revisa las variables "
                              "ECOCHAIN_* y reinicia.", _config_error)
    return _gateway


def set_gateway(gateway) -> None:
    """Para los tests: un gateway falso (o None para volver a no tener blockchain)."""
    global _gateway, _config_error
    _gateway, _config_error = gateway, None


def _unavailable_errors() -> tuple[type[BaseException], ...]:
    return (gateway_module().ChainUnavailable,)


# --- Cola de trabajos (los endpoints la llenan; repository.enqueue_*) ------------------------------

def kick() -> None:
    """Despierta al hilo de fondo (después de un commit que ha añadido trabajos)."""
    _wake.set()


def start_worker() -> None:
    """Arranca el hilo que envía la cola (una vez por proceso; solo si hay blockchain)."""
    global _worker
    if not enabled() or (_worker is not None and _worker.is_alive()):
        return
    _worker = threading.Thread(target=_loop, name="chain-worker", daemon=True)
    _worker.start()
    kick()  # lo que quedara pendiente de antes del arranque


def _loop() -> None:
    while True:
        _wake.wait(timeout=config.CHAIN_RETRY_INTERVAL)
        _wake.clear()
        try:
            process_pending()
        except Exception:  # noqa: BLE001 - el hilo no puede morir por un error: se reintenta
            log.exception("Error procesando la cola de la blockchain")


def process_pending(gateway=None, limit: int = 200) -> int:
    """Envía los trabajos PENDING en orden. Devuelve cuántos ha cerrado (CONFIRMED o FAILED).

    Se para en cuanto la red no responde: el resto espera al siguiente intento, en el mismo orden.
    """
    gw = gateway or get_gateway()
    if gw is None:
        return 0
    unavailable = _unavailable_errors()
    done = 0
    with _process_lock:  # un solo envío a la vez por proceso: los nonces van en orden
        if not _healthy(gw, unavailable):
            return 0
        while done < limit:
            with SessionLocal() as session:
                job = session.execute(text("""
                    SELECT job_id, kind::text AS kind, entity_id::text AS entity_id, dpp_id::text AS dpp_id,
                           credential_version, event_id::text AS event_id, deposit_id::text AS deposit_id,
                           step, step_type
                    FROM chain_jobs WHERE status = 'PENDING' ORDER BY job_id LIMIT 1 FOR UPDATE SKIP LOCKED
                """)).first()
                if job is None:
                    return done
                try:
                    status, tx_hash, error = _run(session, gw, job)
                except unavailable as e:
                    session.rollback()
                    _mark(session, job.job_id, "PENDING", None, f"red no disponible: {e}")
                    session.commit()
                    log.warning("Blockchain no disponible; se reintentará: %s", e)
                    return done
                except Exception as e:  # noqa: BLE001 - un trabajo erróneo no bloquea los siguientes
                    session.rollback()
                    log.exception("Trabajo %s (%s) fallido", job.job_id, job.kind)
                    status, tx_hash, error = "FAILED", None, f"{type(e).__name__}: {e}"
                _mark(session, job.job_id, status, tx_hash, error)
                session.commit()
                if status == "PENDING":  # enviada pero sin confirmar aún: se mira en el próximo intento
                    return done
            done += 1
    return done


def _healthy(gw, unavailable) -> bool:
    """Comprueba la red antes de cada tanda (chainId, contrato) y elige la URL del nodo que responde.

    El gateway de PT5 admite varias URL ("http://127.0.0.1:8545,http://rpcnode:8545": host o
    contenedor), pero solo cambia de URL en health(), y antes de la primera transacción ya hace
    lecturas con la primera: dentro de Docker fallarían siempre. Llamarlo aquí lo evita.
    """
    check = getattr(gw, "health", None)
    if check is None:  # gateway de los tests
        return True
    try:
        check()
        return True
    except unavailable as e:
        log.warning("Blockchain no disponible; se reintentará: %s", e)
        return False


def _mark(session: Session, job_id: int, status: str, tx_hash: str | None, error: str | None) -> None:
    session.execute(text("""
        UPDATE chain_jobs SET status = CAST(:status AS reward_status), tx_hash = COALESCE(:tx, tx_hash),
               last_error = :error, attempts = attempts + 1, updated_at = now()
        WHERE job_id = :id
    """), {"id": job_id, "status": status, "tx": tx_hash, "error": error})


def _run(session: Session, gw, job) -> tuple[str, str | None, str | None]:
    """Ejecuta un trabajo y lleva su resultado a la fila del dato. (estado, tx_hash, error)."""
    if job.kind == "REGISTER_ENTITY":
        entity = _entity(session, job.entity_id)
        account = gw.register_entity(entity.did, entity.eth_address)
        # Una cuenta liberada al desactivar otra entidad se puede reasignar: deja de ser de aquella.
        session.execute(text("""
            UPDATE entities SET chain_account = NULL
            WHERE chain_account = :account AND entity_id <> CAST(:id AS uuid)
        """), {"account": account, "id": job.entity_id})
        session.execute(text("UPDATE entities SET chain_account = :account WHERE entity_id = CAST(:id AS uuid)"),
                        {"account": account, "id": job.entity_id})
        return "CONFIRMED", None, None

    if job.kind == "DEACTIVATE_ENTITY":
        entity = _entity(session, job.entity_id)
        gw.deactivate_entity(entity.did, entity.eth_address)
        session.execute(text("UPDATE entities SET chain_account = NULL WHERE entity_id = CAST(:id AS uuid)"),
                        {"id": job.entity_id})
        return "CONFIRMED", None, None

    if job.kind == "ANCHOR":
        return _anchor(session, gw, job)

    if job.kind == "RECORD_RECYCLING":
        return _record_recycling(session, gw, job)

    raise ValueError(f"Tipo de trabajo desconocido: {job.kind}")


def _entity(session: Session, entity_id: str):
    return session.execute(text("SELECT did, eth_address FROM entities WHERE entity_id = CAST(:id AS uuid)"),
                           {"id": entity_id}).one()


def _anchor(session: Session, gw, job) -> tuple[str, str | None, str | None]:
    """anchorDppSigned de una versión del DPP o de un evento, firmado por quien lo emitió."""
    if job.credential_version is not None:
        row = session.execute(text("""
            SELECT d.product_id, c.credential_jwt, c.issuer_did FROM dpp_credentials c
            JOIN dpps d ON d.dpp_id = c.dpp_id
            WHERE c.dpp_id = CAST(:dpp AS uuid) AND c.version = :version
        """), {"dpp": job.dpp_id, "version": job.credential_version}).one()
        target = ("UPDATE dpp_credentials SET anchor_tx_hash = :tx WHERE dpp_id = CAST(:dpp AS uuid) "
                  "AND version = :version AND anchor_tx_hash IS NULL")
        params = {"dpp": job.dpp_id, "version": job.credential_version}
    else:
        row = session.execute(text("""
            SELECT d.product_id, e.credential_jwt, e.issuer_did FROM lifecycle_events e
            JOIN dpps d ON d.dpp_id = e.dpp_id WHERE e.event_id = CAST(:event AS uuid)
        """), {"event": job.event_id}).one()
        target = ("UPDATE lifecycle_events SET tx_hash = :tx WHERE event_id = CAST(:event AS uuid) "
                  "AND tx_hash IS NULL")
        params = {"event": job.event_id}

    # Dirección de firma del emisor (emisor de confianza en el contrato). La de la plataforma la
    # registra el gateway solo (PLATFORM_PRIVATE_JWK): con None busca el firmante de confianza.
    issuer = None
    if row.issuer_did != PLATFORM_DID:
        issuer = session.execute(text("SELECT eth_address FROM entities WHERE did = :did"),
                                 {"did": row.issuer_did}).scalar_one()
    result = gw.anchor(row.product_id, job.step, row.credential_jwt, row.issuer_did, job.step_type,
                       issuer_address=issuer)
    if result.status == "CONFIRMED":
        session.execute(text(target), {**params, "tx": result.tx_hash})
    return result.status, result.tx_hash, result.reason


def _record_recycling(session: Session, gw, job) -> tuple[str, str | None, str | None]:
    """recordRecycling: marca el envase como reciclado on-chain y acuña los ECO al ciudadano."""
    row = session.execute(text("""
        SELECT d.product_id, d.reward_amount, u.wallet_address FROM deposits d
        JOIN users u ON u.user_id = d.citizen_id WHERE d.deposit_id = CAST(:id AS uuid)
    """), {"id": job.deposit_id}).one()
    if not row.wallet_address:
        result_status, tx_hash, error = "FAILED", None, "el ciudadano no tiene wallet"
    else:
        result = gw.record_recycling(row.product_id, row.wallet_address, int(row.reward_amount))
        result_status, tx_hash, error = result.status, result.tx_hash, result.reason
        # Reintento de algo que ya llegó a la cadena (p. ej. la API se paró antes de guardarlo): el
        # contrato dice "already recycled" y el gateway da el tx original. Solo esta API recicla
        # este envase (one_accepted_deposit_per_dpp), así que esa recompensa es la nuestra.
        if result_status == "FAILED" and error == "already recycled" and tx_hash:
            result_status, error = "CONFIRMED", None
    if result_status in ("CONFIRMED", "FAILED"):
        session.execute(text("""
            UPDATE deposits SET reward_status = CAST(:status AS reward_status), reward_tx_hash = :tx
            WHERE deposit_id = CAST(:id AS uuid)
        """), {"status": result_status, "tx": tx_hash, "id": job.deposit_id})
    return result_status, tx_hash, error


# --- Lecturas en vivo ----------------------------------------------------------------------------

def anchor_matches(session: Session, dpp_id: str, version: int, product_id: str, jwt: str) -> bool | None:
    """onChainAnchorMatches: ¿el digest anclado es el de este JWT? None si no está anclado o no hay red."""
    gw = get_gateway()
    if gw is None:
        return None
    step = session.execute(text("""
        SELECT step FROM chain_jobs
        WHERE kind = 'ANCHOR' AND dpp_id = CAST(:dpp AS uuid) AND credential_version = :version
    """), {"dpp": dpp_id, "version": version}).scalar()
    if step is None:
        return None
    try:
        return gw.anchor_matches(product_id, step, jwt)
    except Exception as e:  # noqa: BLE001 - la verificación no falla porque la red esté caída
        log.warning("No se ha podido leer el ancla on-chain: %s", e)
        return None


def balance_of(wallet: str | None) -> str | None:
    """tokenBalance: saldo ECO de la wallet, como string (0 decimales). None si no hay red."""
    gw = get_gateway()
    if gw is None or not wallet:
        return None
    try:
        return str(gw.balance_of(wallet))
    except Exception as e:  # noqa: BLE001
        log.warning("No se ha podido leer el saldo: %s", e)
        return None
