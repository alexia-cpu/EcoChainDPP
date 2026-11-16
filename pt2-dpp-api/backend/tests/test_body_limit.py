"""Límite de tamaño del cuerpo (app/security/body_limit.py). No necesitan BD: el 413 llega antes."""
from __future__ import annotations

import json

from app import config

LOGIN = "/v1/auth/login"
GRANDE = config.MAX_JSON_BODY_BYTES + 1


def _login_body(size: int) -> bytes:
    """Un JSON de login válido de `size` bytes (la contraseña rellena el resto)."""
    base = json.dumps({"email": "a@b.es", "password": ""}).encode()
    return json.dumps({"email": "a@b.es", "password": "x" * (size - len(base))}).encode()


def _assert_413(r):
    assert r.status_code == 413
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["status"] == 413


def test_json_grande_con_content_length_da_413(client):
    _assert_413(client.post(LOGIN, content=_login_body(GRANDE),
                            headers={"Content-Type": "application/json"}))


def test_json_grande_por_trozos_sin_content_length_da_413(client):
    """Transfer-Encoding: chunked no lleva Content-Length: se cuentan los bytes que llegan."""
    body = _login_body(GRANDE)

    def trozos():
        for i in range(0, len(body), 8192):
            yield body[i:i + 8192]

    _assert_413(client.post(LOGIN, content=trozos(), headers={"Content-Type": "application/json"}))


def test_json_justo_en_el_limite_pasa(client):
    """En el límite no hay 413: llega a la validación normal (contraseña de más de 128 → 422)."""
    r = client.post(LOGIN, content=_login_body(config.MAX_JSON_BODY_BYTES),
                    headers={"Content-Type": "application/json"})
    assert r.status_code != 413


def test_content_length_no_numerico_da_400(client):
    r = client.post(LOGIN, content=b"{}", headers={"Content-Type": "application/json",
                                                   "Content-Length": "abc"})
    assert r.status_code == 400


def test_credencial_por_encima_del_tope_da_413(client):
    """Las credenciales tienen su propio límite (256 KB, 400 en el router); por encima del tope, 413."""
    r = client.post("/v1/dpp", content=b"a" * (config.MAX_CREDENTIAL_BYTES + 2048),
                    headers={"Content-Type": "application/vc+jwt"})
    _assert_413(r)


def test_vc_jwt_en_un_endpoint_json_tambien_tiene_limite(client):
    """Cambiar el Content-Type no sirve para colar un cuerpo enorme: el tope de vc+jwt sigue ahí."""
    r = client.post(LOGIN, content=b"a" * (config.MAX_CREDENTIAL_BYTES + 2048),
                    headers={"Content-Type": "application/vc+jwt"})
    _assert_413(r)


def test_el_413_lleva_cabeceras_cors(client):
    """La web app tiene que poder leer el error desde el navegador."""
    r = client.post(LOGIN, content=_login_body(GRANDE),
                    headers={"Content-Type": "application/json", "Origin": "http://localhost:5173"})
    _assert_413(r)
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_get_sin_cuerpo_no_se_ve_afectado(client):
    assert client.get("/health").status_code == 200
