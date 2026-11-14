"""Tests del Identity Resolver: comprueban que cumple api/resolver.openapi.yaml."""
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as resolver  # noqa: E402
from app import app  # noqa: E402

client = TestClient(app, follow_redirects=False)
ITEM = "6f1c2b8e-4a7d-4e2b-9c1a-3d5e7f9a0b12"
SPEC = Path(__file__).resolve().parents[2] / "api" / "resolver.openapi.yaml"


def linkset_schema():
    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "components": spec["components"], "$ref": "#/components/schemas/Linkset"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_sin_linktype_redirige_al_dpp():
    r = client.get(f"/dpp/{ITEM}")
    assert r.status_code == 302
    assert r.headers["location"] == f"https://api.ecochain.local/v1/dpp/{ITEM}"
    assert 'rel="linkset"' in r.headers["link"]


@pytest.mark.parametrize("lt", ["linkset", "all"])
def test_linkset_cumple_el_contrato(lt):
    r = client.get(f"/dpp/{ITEM}", params={"linkType": lt})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/linkset+json")
    body = r.json()
    Draft202012Validator(linkset_schema()).validate(body)
    ctx = body["linkset"][0]
    assert ctx["anchor"] == f"https://id.ecochain.local/dpp/{ITEM}"
    assert ctx["https://test.uncefact.org/vocabulary/link-type/dpp"][0]["default"] is True


@pytest.mark.parametrize("lt", ["dte", "https://test.uncefact.org/vocabulary/link-type/dte"])
def test_linktype_dte_redirige_al_historial(lt):
    r = client.get(f"/dpp/{ITEM}", params={"linkType": lt})
    assert r.status_code == 302
    assert r.headers["location"].endswith(f"/dpp/{ITEM}/events")


def test_identificador_invalido_da_404():
    assert client.get("/dpp/no-es-un-uuid").status_code == 404


def test_linktype_desconocido_da_404():
    assert client.get(f"/dpp/{ITEM}", params={"linkType": "inventado"}).status_code == 404


# --- Negociación de contenido: navegador → página de la web app, programa → JSON ---------------

BROWSER = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
WEBAPP = "https://app.example.org"


@pytest.fixture
def webapp(monkeypatch):
    monkeypatch.setattr(resolver, "WEBAPP_URL", WEBAPP)


def test_navegador_va_a_la_pagina_de_la_webapp(webapp):
    r = client.get(f"/dpp/{ITEM}", headers={"Accept": BROWSER})
    assert r.status_code == 302 and r.headers["location"] == f"{WEBAPP}/dpp/{ITEM}"
    assert r.headers["vary"] == "Accept"


@pytest.mark.parametrize("accept", [None, "*/*", "application/json", "application/json, text/html;q=0.5",
                                    "text/html;q=0"])
def test_un_programa_sigue_recibiendo_el_json(webapp, accept):
    headers = {"Accept": accept} if accept else {}
    r = client.get(f"/dpp/{ITEM}", headers=headers)
    assert r.headers["location"] == f"https://api.ecochain.local/v1/dpp/{ITEM}"


def test_sin_webapp_configurada_el_navegador_va_al_json():
    r = client.get(f"/dpp/{ITEM}", headers={"Accept": BROWSER})
    assert r.headers["location"] == f"https://api.ecochain.local/v1/dpp/{ITEM}"


def test_linktype_dpp_tambien_negocia(webapp):
    r = client.get(f"/dpp/{ITEM}", params={"linkType": "dpp"}, headers={"Accept": BROWSER})
    assert r.headers["location"] == f"{WEBAPP}/dpp/{ITEM}"


def test_el_historial_solo_tiene_json(webapp):
    r = client.get(f"/dpp/{ITEM}", params={"linkType": "dte"}, headers={"Accept": BROWSER})
    assert r.headers["location"].endswith(f"/v1/dpp/{ITEM}/events")


def test_linkset_con_las_dos_representaciones(webapp):
    body = client.get(f"/dpp/{ITEM}", params={"linkType": "linkset"}).json()
    Draft202012Validator(linkset_schema()).validate(body)
    dpp = body["linkset"][0]["https://test.uncefact.org/vocabulary/link-type/dpp"]
    assert [t["type"] for t in dpp] == ["application/json", "text/html"]
    assert dpp[0]["default"] is True and dpp[1]["href"] == f"{WEBAPP}/dpp/{ITEM}"
