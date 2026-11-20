#!/usr/bin/env python3
"""DPP de demo ya firmados, con su QR, para probar el reciclaje sin preparar nada.

Genera 12 envases de Hacendado (2 por cada clase del modelo de PT1: plastic, glass, cardboard,
metal, battery, clothes) y los firma con su clave de demo (examples/demo-keys/0b6d7e3a-...):

  backend/migrations/demo_dpps_0008/<n>.vc.json   la credencial sin firmar (legible)
  backend/migrations/demo_dpps_0008/<n>.vc.jwt    la credencial firmada: la carga la migración 0008
  examples/demo-dpps/<n>.png                 el QR de cada envase (contenido = productId)
  examples/demo-dpps/hoja-qr.png             los 12 QR en una hoja para imprimir

El QR (= credentialSubject.id) es {ID_BASE}/dpp/{itemNumber}. Por defecto ID_BASE es la URL pública
de VM2 (Tailscale Funnel), donde /dpp/{id} es la página del DPP de la web app: así el QR también se
abre con la cámara del móvil. La primera tanda (migración 0007, carpeta demo_dpps/) usaba el dominio
ficticio https://id.ecochain.local; esos JWT no se tocan.

Los JWT van junto a las migraciones porque la imagen Docker solo copia backend/migrations.
Un JWT ya firmado no se vuelve a firmar (la firma ES256K es aleatoria: cambiaría el digest y
dejaría de coincidir con el que haya en una BD o en la cadena). Para rehacerlos: --force.

Uso (desde pt2-dpp-api/; necesita, además de lo de dpp_vc.py, el paquete qrcode[pil]):
  python3 tools/demo_dpps.py [--id-base https://host] [--force]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dpp_vc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_JWT = ROOT / "backend" / "migrations" / "demo_dpps_0008"
OUT_QR = ROOT / "examples" / "demo-dpps"
KEY = ROOT / "examples" / "demo-keys" / "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5.private.jwk"

MANUFACTURER_ID = "0b6d7e3a-1f2c-4d5e-8a9b-c0d1e2f3a4b5"  # Hacendado (migración 0002)
MANUFACTURER_DID = dpp_vc.did_for_entity(MANUFACTURER_ID)
VALID_FROM = "2026-11-18T09:00:00Z"
ID_BASE = "https://alana.shark-caiman.ts.net"  # VM2 por Tailscale Funnel (17/11)
CPC = {"type": ["IdentifierScheme"], "id": "https://unstats.un.org/unsd/classifications/Econ/cpc",
       "name": "UN Central Product Classification (CPC) v2.1"}
MATERIAL_SCHEME = {"id": "https://api.ecochain.local/voc/material", "name": "EcoChain material codes"}

# (nombre de fichero, clase ML, producto, CPC, packagingType, wasteStream, envase, materiales, peso g,
#  volumen ml o None, instrucciones, [itemNumber de las 2 unidades])
PRODUCTS = [
    ("lata", "metal", "Refresco de cola en lata 330 ml", ("2449", "Otras bebidas no alcohólicas"),
     "ALUMINIUM_CAN", "YELLOW", "Lata de aluminio con anilla",
     [("Cuerpo y anilla", "AL", "Aluminio", 1.0, 0.5)], 13.0, 330,
     "Vaciar y depositar en el contenedor amarillo.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a11", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a12"]),
    ("botella-pet", "plastic", "Agua mineral 500 ml", ("2441", "Aguas minerales y aguas gaseadas, sin azúcar ni aromatizar"),
     "PET_BOTTLE_CLEAR", "YELLOW", "Botella PET transparente con tapón HDPE",
     [("Cuerpo", "PET", "Polietileno tereftalato", 0.92, 0.25), ("Tapón", "HDPE", "Polietileno de alta densidad", 0.08, 0.0)],
     18.5, 500, "Vaciar y depositar con el tapón puesto.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a21", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a22"]),
    ("botella-vidrio", "glass", "Cerveza en botella de vidrio 330 ml", ("2431", "Cerveza de malta"),
     "GLASS_BOTTLE", "GREEN", "Botella de vidrio con chapa de acero",
     [("Botella", "GLASS", "Vidrio", 0.97, 0.6), ("Chapa", "STEEL", "Acero", 0.03, 0.0)], 190.0, 330,
     "Depositar sin la chapa en el contenedor verde.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a31", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a32"]),
    ("brick", "cardboard", "Leche entera en brick 1 L", ("2211", "Leche líquida procesada"),
     "LIQUID_CARTON", "YELLOW", "Brick de cartón con capas de PE y aluminio",
     [("Cartón", "PAPER", "Cartón", 0.75, 0.0), ("Capas", "PE", "Polietileno", 0.2, 0.0), ("Barrera", "AL", "Aluminio", 0.05, 0.0)],
     28.0, 1000, "Vaciar, aplanar y depositar en el contenedor amarillo.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a41", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a42"]),
    ("pila", "battery", "Pila alcalina AA 1,5 V", ("4641", "Pilas y baterías primarias"),
     "BATTERY", "CLEAN_POINT", "Pila alcalina cilíndrica",
     [("Carcasa", "STEEL", "Acero", 0.25, 0.0), ("Electrodos", "ZN-MNO2", "Zinc y dióxido de manganeso", 0.75, 0.0)],
     23.0, None, "No tirar a la basura: llevar al punto limpio.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a51", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a52"]),
    ("camiseta", "clothes", "Camiseta de algodón talla M", ("2822", "Camisetas y camisetas interiores de punto"),
     "CLOTHING", "CLEAN_POINT", "Camiseta de algodón sin envase",
     [("Tejido", "COTTON", "Algodón", 1.0, 0.0)], 150.0, None,
     "Llevar al contenedor de ropa o al punto limpio.",
     ["3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a61", "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a62"]),
]


def build_vc(item_id: str, unit: int, p, id_base: str = ID_BASE) -> dict:
    _, _, name, (cpc_code, cpc_name), packaging, stream, description, materials, weight, volume, instr, _ = p
    dims = {"weight": {"value": weight, "unit": "GRM"}}
    if volume:
        dims["volume"] = {"value": volume, "unit": "MLT"}
    party = {"type": ["Party"], "id": MANUFACTURER_DID, "name": "Hacendado"}
    return {
        "@context": ["https://www.w3.org/ns/credentials/v2",
                     "https://vocabulary.uncefact.org/untp/0.8.0/context/",
                     "https://api.ecochain.local/contexts/ecochain/0.2.0/context.jsonld"],
        "type": ["DigitalProductPassport", "VerifiableCredential"],
        "id": f"https://api.ecochain.local/v1/dpp/{item_id}",
        "name": f"Digital Product Passport — {name} (unidad {item_id[:8]}-{unit})",
        "issuer": party,
        "validFrom": VALID_FROM,
        "credentialSubject": {
            "type": ["Product"],
            "id": f"{id_base}/dpp/{item_id}",
            "name": name,
            "idScheme": {"type": ["IdentifierScheme"], "id": f"{id_base}/dpp",
                         "name": "EcoChain item identifier"},
            "idGranularity": "item",
            "itemNumber": item_id,
            "batchNumber": "DEMO-2026-11",
            "productionDate": "2026-11-18",
            "productCategory": [{"type": ["Classification"], "code": cpc_code, "name": cpc_name, "idScheme": CPC}],
            "producedAtFacility": {"type": ["Facility"],
                                   "id": f"{id_base}/facility/hacendado-barcelona",
                                   "name": "Planta demo, Barcelona"},
            "countryOfProduction": {"countryCode": "ES", "countryName": "Spain"},
            "relatedParty": [{"role": "manufacturer", "party": {
                **party, "registeredId": "B00000000",
                "idScheme": {"type": ["IdentifierScheme"], "id": "https://sede.agenciatributaria.gob.es/nif",
                             "name": "NIF (Agencia Tributaria)"},
                "registrationCountry": {"countryCode": "ES"}}}],
            "packaging": {
                "description": description,
                "dimensions": dims,
                "materialUsed": [{"name": part, "originCountry": {"countryCode": "ES"},
                                  "materialType": {"code": code, "name": mat, "idScheme": MATERIAL_SCHEME},
                                  "massFraction": frac, "recycledMassFraction": rec, "hazardous": code == "ZN-MNO2"}
                                 for part, code, mat, frac, rec in materials],
            },
            "characteristics": {"packagingType": packaging, "wasteStream": stream, "recyclable": True,
                                "recyclingInstructions": instr},
        },
    }


def qr_image(text: str, caption: str) -> Image.Image:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(text)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    out = Image.new("RGB", (img.width, img.height + 40), "white")
    out.paste(img, (0, 0))
    ImageDraw.Draw(out).text((img.width // 2, img.height + 8), caption, fill="black", font=font, anchor="mt")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--id-base", default=ID_BASE, help=f"dominio de los QR (por defecto {ID_BASE})")
    ap.add_argument("--force", action="store_true", help="volver a firmar los que ya existen")
    a = ap.parse_args()

    jwk = json.loads(KEY.read_text(encoding="utf-8"))
    priv = dpp_vc.key_from_jwk(jwk)
    OUT_JWT.mkdir(parents=True, exist_ok=True)
    OUT_QR.mkdir(parents=True, exist_ok=True)
    tiles = []
    for p in PRODUCTS:
        for unit, item_id in enumerate(p[-1], start=1):
            stem = f"{p[0]}-{unit}"
            vc = build_vc(item_id, unit, p, a.id_base.rstrip("/"))
            (OUT_JWT / f"{stem}.vc.json").write_text(json.dumps(vc, indent=2, ensure_ascii=False) + "\n",
                                                     encoding="utf-8")
            jwt_path = OUT_JWT / f"{stem}.vc.jwt"
            if a.force or not jwt_path.exists():
                jwt_path.write_text(dpp_vc.issue_vc(vc, priv, jwk["kid"]), encoding="utf-8")
            elif json.loads(dpp_vc.b64u_dec(jwt_path.read_text().split(".")[1])) != vc:
                print(f"AVISO: {jwt_path.name} no coincide con su .vc.json (usa --force para volver a firmar)")
            tile = qr_image(vc["credentialSubject"]["id"], f"{stem} · {p[1]}")
            tile.save(OUT_QR / f"{stem}.png")
            tiles.append(tile)
            print(f"{stem:18} {p[1]:9} {vc['credentialSubject']['id']}")

    cols, w, h = 4, tiles[0].width, tiles[0].height
    sheet = Image.new("RGB", (cols * w, -(-len(tiles) // cols) * h), "white")
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % cols) * w, (i // cols) * h))
    sheet.save(OUT_QR / "hoja-qr.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
