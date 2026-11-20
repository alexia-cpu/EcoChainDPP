#!/usr/bin/env python3
"""Prueba de humo de la API desplegada (VM2 o local), solo con la librería estándar.

No gasta ningún DPP de demo: el depósito se envía con confianza 0.10, así que la API lo
rechaza (LOW_CONFIDENCE) y el envase sigue igual. Solo deja un depósito REJECTED en la BD.

Uso (VM2, con la VPN de la UPC y el túnel abierto en otra terminal):
    ssh -p 22041 -L 18000:127.0.0.1:8000 alumne@nattech.fib.upc.edu
    python3 tools/smoke_vm2.py                         # por defecto http://127.0.0.1:18000
    python3 tools/smoke_vm2.py http://127.0.0.1:8000   # API local
    python3 tools/smoke_vm2.py --solo-lectura          # sin sesión ni depósito

Hace 2 logins (CalvoCalvet y PuntVerd): el límite es de 5 por minuto e IP, y en VM2
todas las peticiones llegan desde la misma IP. No lo lances dos veces seguidas.
"""
import json
import sys
import urllib.error
import urllib.request
import uuid

DEMO = "3f0a6c1e-8b2d-4e57-9a13-6c7d8e9f0a"
DEMO_DPPS = {  # sufijo → (nombre, categoría del ML)
    "11": ("lata-1", "metal"), "12": ("lata-2", "metal"),
    "21": ("botella-pet-1", "plastic"), "22": ("botella-pet-2", "plastic"),
    "31": ("botella-vidrio-1", "glass"), "32": ("botella-vidrio-2", "glass"),
    "41": ("brick-1", "cardboard"), "42": ("brick-2", "cardboard"),
    "51": ("pila-1", "battery"), "52": ("pila-2", "battery"),
    "61": ("camiseta-1", "clothes"), "62": ("camiseta-2", "clothes"),
}
PUNTO = "1b6f675f-765b-4971-b8d4-bc8fe279d84d"
USUARIOS = {
    "ciudadano": ("calvocalvet@ecochain.local", "CalvoCalvet-Demo-2026"),
    "punto": ("puntverd@ecochain.local", "PuntVerd-Demo-2026"),
}

fallos = 0


def pedir(metodo, url, cuerpo=None, token=None, cabeceras=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, method=metodo)
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    for k, v in (cabeceras or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            texto = r.read().decode()
            return r.status, (json.loads(texto) if texto else None)
    except urllib.error.HTTPError as e:
        texto = e.read().decode()
        try:
            return e.code, json.loads(texto)
        except ValueError:
            return e.code, texto
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


def check(nombre, ok, detalle=""):
    global fallos
    if not ok:
        fallos += 1
    print(f"{'OK ' if ok else 'KO '} {nombre}" + (f"  → {detalle}" if detalle else ""))
    return ok


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    solo_lectura = "--solo-lectura" in sys.argv
    base = (args[0] if args else "http://127.0.0.1:18000").rstrip("/")
    api = base + "/v1"
    print(f"API: {base}\n")

    s, b = pedir("GET", base + "/health")
    if not check("GET /health", s == 200, b):
        print("\nNo se llega a la API: ¿VPN y túnel SSH abiertos?")
        return 1

    s, b = pedir("GET", api + "/platform/did.json")
    check("GET /platform/did.json (clave de la plataforma cargada)", s == 200, "" if s == 200 else f"{s} {b}")

    tokens = {}
    for rol, (email, pwd) in USUARIOS.items():
        s, b = pedir("POST", api + "/auth/login", {"email": email, "password": pwd})
        ok = s == 200 and isinstance(b, dict) and "accessToken" in b
        check(f"login {rol} ({email})", ok, "" if ok else f"{s} {b}")
        if ok:
            tokens[rol] = b["accessToken"]

    if "ciudadano" in tokens:
        s, b = pedir("GET", api + "/users/me", token=tokens["ciudadano"])
        check("GET /users/me (ciudadano)", s == 200,
              f"wallet {b.get('walletAddress')}, ECO {b.get('tokenBalance')}" if s == 200 else f"{s} {b}")

    # Migraciones 0007/0008: los 12 DPP de demo y en qué estado están.
    print("\nDPP de demo (migraciones 0007/0008):")
    libres, encontrados = [], 0
    for suf, (nombre, cat) in DEMO_DPPS.items():
        s, b = pedir("GET", f"{api}/dpp/{DEMO}{suf}")
        if s == 200:
            encontrados += 1
            print(f"    {nombre:17} {b['status']:12} ancla: {'sí' if b.get('anchorTxHash') else 'no'}")
            if b["status"] != "RECYCLED":
                libres.append((suf, nombre, cat, b["productId"]))
        else:
            check(f"GET /dpp/{DEMO}{suf} ({nombre})", False, f"{s} {b}")
    check("los 12 DPP de demo existen (0007/0008 aplicadas)", encontrados == 12,
          f"{encontrados}/12, {len(libres)} sin reciclar")

    if libres:
        suf, nombre, cat, producto = libres[0]
        s, b = pedir("POST", f"{api}/dpp/{DEMO}{suf}/verify", token=tokens.get("punto"))
        ok = s == 200 and isinstance(b, dict) and b.get("valid") is True
        check(f"verify {nombre} (firma ES256K + did:web)", ok, "" if ok else f"{s} {b}")

    if solo_lectura or not libres or not {"ciudadano", "punto"} <= tokens.keys():
        print(f"\n{'Todo OK' if fallos == 0 else f'{fallos} fallo(s)'}")
        return 1 if fallos else 0

    # Flujo del punto limpio sin gastar el envase: confianza baja → REJECTED (LOW_CONFIDENCE).
    print("\nFlujo de reciclaje (sin gastar ningún DPP):")
    s, b = pedir("POST", api + "/recycling/sessions", {"pointId": PUNTO}, token=tokens["ciudadano"])
    if s == 409 and isinstance(b, dict) and b.get("sessionId"):  # quedó una abierta de antes
        pedir("DELETE", f"{api}/recycling/sessions/{b['sessionId']}", token=tokens["ciudadano"])
        s, b = pedir("POST", api + "/recycling/sessions", {"pointId": PUNTO}, token=tokens["ciudadano"])
    if not check("abrir sesión (ciudadano en Punt Verd)", s == 201, "" if s == 201 else f"{s} {b}"):
        return 1
    sesion = b["sessionId"]
    try:
        deposito = {"productId": producto,  # el QR tal cual, sea cual sea el dominio (0007 o 0008)
                    "classification": {"materialCategory": cat, "confidence": 0.10,
                                       "modelVersion": "smoke-test"}}
        s, b = pedir("POST", api + "/recycling/deposits", deposito, token=tokens["punto"],
                     cabeceras={"Idempotency-Key": str(uuid.uuid4())})
        ok = s == 201 and isinstance(b, dict) and b.get("result") == "REJECTED" \
            and "LOW_CONFIDENCE" in b.get("reasons", [])
        check(f"depósito de {nombre} con confianza 0.10 → REJECTED/LOW_CONFIDENCE", ok,
              "" if ok else f"{s} {b}")
    finally:
        s, _ = pedir("DELETE", f"{api}/recycling/sessions/{sesion}", token=tokens["ciudadano"])
        check("cerrar sesión", s == 204, s)

    s, b = pedir("GET", f"{api}/dpp/{DEMO}{suf}")
    check(f"{nombre} sigue sin reciclar", s == 200 and b["status"] != "RECYCLED", b.get("status") if s == 200 else s)

    print(f"\n{'Todo OK' if fallos == 0 else f'{fallos} fallo(s)'}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
