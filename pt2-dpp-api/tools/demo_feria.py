#!/usr/bin/env python3
"""Botella PET de la demo del 27/11 (formato feria): DPP y DTE ya firmados, y el QR para imprimir.

A diferencia de los 12 DPP de demo, estos DPP NO se cargan en ninguna migración: se suben en directo
desde la web app (Hacendado, /register-dpp). El QR solo contiene el productId, que queda fijado al
firmar, así que se puede imprimir y pegar en la botella antes de que el DPP exista en la API.

Dos juegos, cada uno con su propia botella (cada envase solo se recicla una vez, también on-chain):
  assaig  para ensayar desde ya (todas las horas son del 23/11 por la mañana, ya pasadas)
  demo    para el viernes 27/11; no subir NADA de este juego antes de la demo

Historia del juego "demo" (horas de Barcelona, CET):
  23/11 09:00  Hacendado fabrica la botella y firma su DPP (validFrom)
  25/11 08:30  Hacendado la envía desde la planta (SHIPPED)
  25/11 17:00  llega a Supermercats Cal Jordi (RECEIVED)
  26/11 19:30  Cal Jordi la vende (SOLD)
  27/11        el ciudadano se la bebe y la lleva al Punt Verd en la demo (RECYCLED, lo firma la plataforma)
Todo es anterior al 27/11 a propósito: la API rechaza un eventTime en el futuro, y así funciona sea
cual sea la hora de la demo. El orden de subida en la demo es: DPP, 1-shipped, 2-received, 3-sold.

Genera, en examples/demo-feria/<juego>/:
  botella-pet-<juego>.vc.json / .vc.jwt     el DPP (lo sube Hacendado)
  1-shipped.vc.json / .vc.jwt               lo sube Hacendado ("Ship to store")
  2-received.vc.json / .vc.jwt              lo sube Cal Jordi ("Mark as received")
  3-sold.vc.json / .vc.jwt                  lo sube Cal Jordi ("Mark as sold")
  qr.png                                    el QR de la botella
y examples/demo-feria/hoja-qr.png con los dos QR, grandes, para imprimir.

Un JWT ya firmado no se vuelve a firmar (la firma ES256K es aleatoria y el digest cambiaría);
para rehacerlos, --force. Al acabar, verifica cada JWT con las claves de examples/demo-keys/.

Uso (desde pt2-dpp-api/, con las dependencias de demo_dpps.py):
  python3 tools/demo_feria.py [--force]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_dpps  # noqa: E402
import demo_dtes  # noqa: E402
import dpp_vc  # noqa: E402

OUT = demo_dpps.ROOT / "examples" / "demo-feria"
TZ = demo_dtes.TZ
PET = next(p for p in demo_dpps.PRODUCTS if p[0] == "botella-pet")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=TZ)


# juego: (itemNumber, unidad, lote, fabricación/validFrom, [envío, recepción, venta])
SETS = {
    "assaig": ("3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a71", 3, "FERIA-ASSAIG-2026-11",
               at(23, 7), [at(23, 8, 0), at(23, 8, 45), at(23, 9, 30)]),
    "demo": ("3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a72", 4, "FERIA-2026-11-27",
             at(23, 9), [at(25, 8, 30), at(25, 17, 0), at(26, 19, 30)]),
}
STEPS = ("shipped", "received", "sold")


def build_dpp(item_id: str, unit: int, batch: str, made: datetime) -> dict:
    vc = demo_dpps.build_vc(item_id, unit, PET)
    vc["validFrom"] = made.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    vc["credentialSubject"]["batchNumber"] = batch
    vc["credentialSubject"]["productionDate"] = made.date().isoformat()
    return vc


def sign_once(vc: dict, jwt_path: Path, key, force: bool) -> dict:
    """Firma vc en jwt_path salvo que ya exista; devuelve lo que hay realmente firmado."""
    if force or not jwt_path.exists():
        jwt_path.write_text(dpp_vc.issue_vc(vc, *key), encoding="utf-8")
    signed = json.loads(dpp_vc.b64u_dec(jwt_path.read_text(encoding="utf-8").split(".")[1]))
    if signed != vc:
        print(f"AVISO: {jwt_path.name} ya estaba firmado con otro contenido; se deja como está (--force para rehacerlo)")
    jwt_path.with_name(jwt_path.name.replace(".vc.jwt", ".vc.json")).write_text(
        json.dumps(signed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return signed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="volver a firmar los que ya existen")
    a = ap.parse_args()

    keys = {}
    for entity_id, _ in (demo_dtes.HACENDADO, demo_dtes.CAL_JORDI):
        jwk = json.loads((demo_dtes.KEYS / f"{entity_id}.private.jwk").read_text(encoding="utf-8"))
        keys[entity_id] = (dpp_vc.key_from_jwk(jwk), jwk["kid"])
    docs = {d["id"]: d for d in (json.loads(p.read_text(encoding="utf-8"))
                                 for p in demo_dtes.KEYS.glob("*.did.json"))}
    dpp_schema = json.loads((dpp_vc.SCHEMAS / "dpp.schema.json").read_text(encoding="utf-8"))
    dte_schema = json.loads(dpp_vc.DTE_SCHEMA.read_text(encoding="utf-8"))
    hacendado_did = dpp_vc.did_for_entity(demo_dtes.HACENDADO[0])

    failed, tiles = 0, []
    for name, (item_id, unit, batch, made, times) in SETS.items():
        # Se verifica como lo hará la API al subirlo: hoy, o justo después de la venta si aún no ha llegado
        # (los DTE de "demo" llevan validFrom del 25-26/11 y hoy fallarían "fuera de su periodo de validez")
        now = max(datetime.now(timezone.utc), times[-1] + timedelta(minutes=1))
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        stem = f"botella-pet-{name}"
        dpp_path = out / f"{stem}.vc.jwt"
        dpp = sign_once(build_dpp(item_id, unit, batch, made), dpp_path, keys[demo_dtes.HACENDADO[0]], a.force)
        checks, _, errors = dpp_vc.verify_vc_jwt(dpp_path.read_text(encoding="utf-8"), lambda d: docs[d],
                                                 dpp_schema, expected_issuer=hacendado_did, now=now)
        failed += not checks.valid
        print(f"{name:7} {dpp_path.name:28} {dpp['validFrom']:26} {'OK' if checks.valid else 'ERROR ' + '; '.join(errors)}")

        previous = datetime.fromisoformat(dpp["validFrom"].replace("Z", "+00:00"))
        for n, (step, when) in enumerate(zip(STEPS, times), start=1):
            vc, actor = demo_dtes.build_dte(dpp, step, when)
            jwt_path = out / f"{n}-{step}.vc.jwt"
            signed = sign_once(vc, jwt_path, keys[actor[0]], a.force)
            event_time = datetime.fromisoformat(signed["credentialSubject"][0]["eventTime"])
            checks, _, errors = dpp_vc.verify_dte_jwt(jwt_path.read_text(encoding="utf-8"), lambda d: docs[d],
                                                      dte_schema, expected_issuer=dpp_vc.did_for_entity(actor[0]), now=now)
            if event_time < previous:
                errors.append("fuera de orden")
            ok = checks.valid and event_time >= previous
            failed += not ok
            previous = event_time
            print(f"{name:7} {jwt_path.name:28} {signed['credentialSubject'][0]['eventTime']:26} "
                  f"{actor[1]:24} {'OK' if ok else 'ERROR ' + '; '.join(errors)}")

        tile = demo_dpps.qr_image(dpp["credentialSubject"]["id"], f"{stem} · plastic")
        tile.save(out / "qr.png")
        tiles.append(tile)
        print(f"{name:7} QR = {dpp['credentialSubject']['id']}")

    w, h = tiles[0].width, tiles[0].height
    sheet = Image.new("RGB", (len(tiles) * w, h), "white")
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i * w, 0))
    sheet.save(OUT / "hoja-qr.png")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
