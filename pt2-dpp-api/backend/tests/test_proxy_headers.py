"""Límite de login por IP detrás de un proxy (FORWARDED_ALLOW_IPS). Ver docs/seguridad.md §2.1.

Quien lee X-Forwarded-For es uvicorn (ProxyHeadersMiddleware), no la app. Aquí se monta ese mismo
middleware delante de la app, como hace uvicorn. Para TestClient el cliente siempre es "testclient":
en los tests hace de proxy (el puente de la web app o el Ingress).
"""
from __future__ import annotations

import itertools

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import config
from app.main import app

_emails = itertools.count()


def proxied_client(trusted: str) -> TestClient:
    return TestClient(ProxyHeadersMiddleware(app, trusted_hosts=trusted))


def attempt(client, forwarded_for: str):
    """Login con un email distinto cada vez: así solo cuenta el límite por IP."""
    return client.post("/v1/auth/login", headers={"X-Forwarded-For": forwarded_for},
                       json={"email": f"nadie{next(_emails)}@example.com", "password": "contraseña-larga-123"})


def exhaust(client, forwarded_for: str):
    for _ in range(config.LOGIN_RATE_LIMIT):
        assert attempt(client, forwarded_for).status_code == 401


def test_trusted_proxy_each_client_has_its_own_limit(db):
    with proxied_client("testclient") as c:
        exhaust(c, "83.40.1.7")
        assert attempt(c, "83.40.1.7").status_code == 429
        assert attempt(c, "83.40.1.8").status_code == 401  # otro ciudadano detrás del mismo proxy


def test_chain_of_trusted_proxies_reaches_the_real_client(db):
    # navegador → nginx (172.18.0.5) → puente ("testclient") → API, como en la web app de PT4
    with proxied_client("testclient,172.16.0.0/12") as c:
        exhaust(c, "83.40.1.7, 172.18.0.5")
        assert attempt(c, "83.40.1.7").status_code == 429  # es el mismo cliente


def test_client_cannot_escape_by_adding_fake_ips(db):
    # El atacante pone IPs inventadas; el proxy añade la real al final. Cuenta la de más a la derecha
    # que no es de confianza, así que las inventadas no cambian nada.
    with proxied_client("testclient") as c:
        for fake in range(config.LOGIN_RATE_LIMIT):
            assert attempt(c, f"6.6.6.{fake}, 83.40.1.7").status_code == 401
        assert attempt(c, "9.9.9.9, 83.40.1.7").status_code == 429


def test_header_ignored_from_untrusted_peer(db):
    # Por defecto solo se confía en 127.0.0.1: un cliente directo no puede cambiar su IP con la cabecera.
    with proxied_client("127.0.0.1") as c:
        for fake in range(config.LOGIN_RATE_LIMIT):
            assert attempt(c, f"6.6.6.{fake}").status_code == 401
        assert attempt(c, "6.6.6.99").status_code == 429


@pytest.mark.parametrize("value", [["*"], ["10.0.0.1", "*"]])
def test_trusting_everyone_is_refused(monkeypatch, value):
    monkeypatch.setattr(config, "FORWARDED_ALLOW_IPS", value)
    with pytest.raises(RuntimeError, match="FORWARDED_ALLOW_IPS"):
        config.check()


def test_explicit_proxies_are_accepted(monkeypatch):
    monkeypatch.setattr(config, "FORWARDED_ALLOW_IPS", ["127.0.0.1", "172.16.0.0/12"])
    config.check()
