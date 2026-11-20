#!/usr/bin/env python3
"""DTE de demo ya firmados: envío, recepción y venta de algunos envases de demo (cadena de suministro).

Para que en la web app Hacendado pueda pulsar "Ship to store" y Cal Jordi "Mark as received" y
"Mark as sold" subiendo un .vc.jwt (POST /v1/dpp/{id}/events), sin firmar nada en el navegador.

Por cada envase genera, en examples/demo-dtes/<juego>/:
  <envase>-1-shipped.vc.json/.vc.jwt    SHIPPED  (MANUFACTURED → IN_TRANSIT), lo firma Hacendado
  <envase>-2-received.vc.json/.vc.jwt   RECEIVED (IN_TRANSIT → IN_STORE), lo firma Cal Jordi
  <envase>-3-sold.vc.json/.vc.jwt       SOLD     (IN_STORE → SOLD), lo firma Cal Jordi

Juegos (acordado con Cristian el 20/11): "assaig" (pila-1, camiseta-1) para ensayar y "demo"
(lata-1, botella-vidrio-1, brick-1) para el 27/11. El resto de envases de demo no se tocan.

Reglas de la API que hay que respetar:
- Cada DTE solo se puede subir una vez (mismo DTE o mismo eventID → 409) y en orden.
- eventTime no puede estar en el futuro ni ser anterior al último evento del DPP. Por eso las horas
  son del pasado y crecientes (envío < recepción < venta); los DTE no caducan (no llevan validUntil).
- epcList es el productId del DPP (el contenido del QR), leído de backend/migrations/demo_dpps_0008/.

Como en demo_dpps.py, un JWT ya firmado no se vuelve a firmar (la firma ES256K es aleatoria y el
digest cambiaría); para rehacerlos, --force (y entonces con horas nuevas). Al acabar, verifica cada
JWT con las claves públicas de examples/demo-keys/.

Uso (desde pt2-dpp-api/, con las dependencias de dpp_vc.py):
  python3 tools/demo_dtes.py [--at 2026-11-20T09:00:00+01:00] [--force]
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dpp_vc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DPPS = ROOT / "backend" / "migrations" / "demo_dpps_0008"
OUT = ROOT / "examples" / "demo-dtes"
KEYS = ROOT / "examples" / "demo-keys"

HACENDADO = ("0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5", "Hacendado")
CAL_JORDI = ("31c3ba83-5a6c-4083-9a37-d9a60bd266ed", "Supermercats Cal Jordi")
FACTORY = "https://id.ecochain.local/facility/fabricante-demo-barcelona"
SHOP = "https://id.ecochain.local/facility/cal-jordi-barcelona"
SETS = {"assaig": ["pila-1", "camiseta-1"], "demo": ["lata-1", "botella-vidrio-1", "brick-1"]}
TZ = timezone(timedelta(hours=1))  # Barcelona en noviembre (CET)
# Para que los eventID sean siempre los mismos para el mismo envase y paso (uuid5)
NAMESPACE = uuid.UUID("5d0c8f3e-2b1a-4c6d-9e7f-0a1b2c3d4e5f")


def build_dte(dpp: dict, step: str, at: datetime) -> tuple[dict, tuple[str, str]]:
    subject = dpp["credentialSubject"]
    dpp_id, product_id, product = subject["itemNumber"], subject["id"], subject["name"]
    event_id = str(uuid.uuid5(NAMESPACE, f"{dpp_id}/{step}"))
    did = dpp_vc.did_for_entity
    if step == "shipped":
        actor = HACENDADO
        name = f"Envío — {product} (unidad {dpp_id[:8]}) sale de fábrica"
        event = {"bizStep": "shipping", "disposition": "in_transit", "readPoint": {"id": FACTORY},
                 "sourceList": [{"type": "owning_party", "source": did(HACENDADO[0])},
                                {"type": "possessing_party", "source": did(HACENDADO[0])}]}
    elif step == "received":
        actor = CAL_JORDI
        name = f"Recepción — {product} (unidad {dpp_id[:8]}) llega a {CAL_JORDI[1]}"
        event = {"bizStep": "receiving", "disposition": "sellable_accessible", "readPoint": {"id": SHOP},
                 "bizLocation": {"id": SHOP},
                 "sourceList": [{"type": "possessing_party", "source": did(CAL_JORDI[0])}]}
    else:
        actor = CAL_JORDI
        name = f"Venta — {product} (unidad {dpp_id[:8]}) vendida en {CAL_JORDI[1]}"
        event = {"bizStep": "retail_selling", "disposition": "retail_sold", "readPoint": {"id": SHOP},
                 "bizLocation": {"id": SHOP},
                 "destinationList": [{"type": "owning_party", "destination": "urn:ecochain:consumer"}]}
    local = at.astimezone(TZ)
    vc = {
        "@context": ["https://www.w3.org/ns/credentials/v2",
                     "https://vocabulary.uncefact.org/untp/0.8.0/context/",
                     "https://ref.gs1.org/standards/epcis/2.0.0/epcis-context.jsonld"],
        "type": ["DigitalTraceabilityEvent", "VerifiableCredential"],
        "id": f"https://{dpp_vc.DID_HOST}/v1/dpp/{dpp_id}/events/{event_id}",
        "name": name,
        "issuer": {"type": ["Party"], "id": did(actor[0]), "name": actor[1]},
        "validFrom": at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "credentialSubject": [{
            "type": "ObjectEvent",
            "eventID": f"urn:uuid:{event_id}",
            "eventTime": local.isoformat(timespec="seconds"),
            "eventTimeZoneOffset": local.strftime("%z")[:3] + ":" + local.strftime("%z")[3:],
            "epcList": [product_id],
            "action": "OBSERVE",
            **event,
        }],
    }
    return vc, actor


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--at", help="hora del envío (ISO 8601 con zona); por defecto, hace 3 h. "
                                 "La recepción es 1 h después y la venta 2 h después")
    ap.add_argument("--force", action="store_true", help="volver a firmar los que ya existen")
    a = ap.parse_args()

    start = (datetime.fromisoformat(a.at) if a.at else
             datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=3))
    if start.tzinfo is None:
        ap.error("--at tiene que llevar zona horaria")
    if start + timedelta(hours=2) > datetime.now(timezone.utc):
        ap.error("la venta quedaría en el futuro: la API la rechazaría")

    keys = {}
    for entity_id, _ in (HACENDADO, CAL_JORDI):
        jwk = json.loads((KEYS / f"{entity_id}.private.jwk").read_text(encoding="utf-8"))
        keys[entity_id] = (dpp_vc.key_from_jwk(jwk), jwk["kid"])
    docs = {d["id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in KEYS.glob("*.did.json"))}
    schema = json.loads(dpp_vc.DTE_SCHEMA.read_text(encoding="utf-8"))

    failed = 0
    for set_name, stems in SETS.items():
        out = OUT / set_name
        out.mkdir(parents=True, exist_ok=True)
        for stem in stems:
            dpp = json.loads((DPPS / f"{stem}.vc.json").read_text(encoding="utf-8"))
            for n, step in enumerate(("shipped", "received", "sold"), start=1):
                base = out / f"{stem}-{n}-{step}"
                json_path, jwt_path = base.with_suffix(".vc.json"), base.with_suffix(".vc.jwt")
                if jwt_path.exists() and not a.force:
                    vc = json.loads(dpp_vc.b64u_dec(jwt_path.read_text(encoding="utf-8").split(".")[1]))
                else:
                    vc, actor = build_dte(dpp, step, start + timedelta(hours=n - 1))
                    priv, kid = keys[actor[0]]
                    jwt_path.write_text(dpp_vc.issue_vc(vc, priv, kid), encoding="utf-8")
                json_path.write_text(json.dumps(vc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                jwt = jwt_path.read_text(encoding="utf-8")
                checks, _, errors = dpp_vc.verify_dte_jwt(jwt, lambda d: docs[d], schema)
                failed += not checks.valid
                print(f"{set_name:7} {jwt_path.name:32} {vc['credentialSubject'][0]['eventTime']}  "
                      f"{'OK' if checks.valid else 'ERROR ' + '; '.join(errors)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
