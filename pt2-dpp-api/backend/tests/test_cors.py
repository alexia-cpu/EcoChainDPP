"""CORS: solo el origen configurado (conftest: http://localhost:5173) puede leer respuestas desde el navegador."""
from __future__ import annotations

import pytest

from app import config

WEB_APP = "http://localhost:5173"


def preflight(client, origin, method="POST", headers="authorization,content-type,idempotency-key"):
    return client.options("/v1/recycling/deposits", headers={
        "Origin": origin, "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": headers})


def test_preflight_from_the_web_app_is_allowed(client):
    r = preflight(client, WEB_APP)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == WEB_APP
    assert "POST" in r.headers["access-control-allow-methods"]
    allowed = r.headers["access-control-allow-headers"].lower()
    assert all(h in allowed for h in ("authorization", "content-type", "idempotency-key"))
    assert "access-control-allow-credentials" not in r.headers  # Bearer, no cookies


def test_preflight_from_another_origin_is_refused(client):
    r = preflight(client, "https://evil.example")
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


def test_unexpected_method_or_header_is_refused(client):
    assert preflight(client, WEB_APP, method="PUT").status_code == 400
    assert preflight(client, WEB_APP, headers="x-otra-cabecera").status_code == 400


def test_simple_request_gets_the_header_only_for_the_web_app(client):
    ok = client.get("/health", headers={"Origin": WEB_APP})
    assert ok.headers["access-control-allow-origin"] == WEB_APP
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_errors_also_carry_cors_headers(client):
    # Si no, la web app no podría leer el problem+json de un 401 o un 404.
    r = client.get("/v1/users/me", headers={"Origin": WEB_APP})
    assert r.status_code == 401
    assert r.headers["access-control-allow-origin"] == WEB_APP


def test_web_app_can_read_location_and_retry_after(client):
    r = client.get("/health", headers={"Origin": WEB_APP})
    exposed = r.headers["access-control-expose-headers"].lower()
    assert "location" in exposed and "retry-after" in exposed


@pytest.mark.parametrize("origin", ["*", "http://localhost:5173/", "localhost:5173",
                                    "https://app.example/ruta", "ftp://app.example"])
def test_invalid_origin_stops_the_api(monkeypatch, origin):
    monkeypatch.setattr(config, "CORS_ALLOWED_ORIGINS", [origin])
    with pytest.raises(RuntimeError, match="CORS_ALLOWED_ORIGINS"):
        config.check()


def test_valid_origins_pass(monkeypatch):
    monkeypatch.setattr(config, "CORS_ALLOWED_ORIGINS", [WEB_APP, "https://app.ecochain.local:8443"])
    config.check()
