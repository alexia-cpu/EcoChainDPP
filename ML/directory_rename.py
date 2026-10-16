#!/usr/bin/env python3
import os
import sys

def reanomenar_directori(directori: str, prefix: str, digits: int = 3):
    """
    Reanomena tots els fitxers d'un directori a 'prefix_001.ext', 'prefix_002.ext', etc.
    
    :param directori: Camí de la carpeta amb els fitxers.
    :param prefix: El nom base que tindran els fitxers.
    :param digits: Nombre de dígits per al número correlatiu (3 -> 001, 002...).
    """
    # 1. Validar que la carpeta existeix
    if not os.path.exists(directori):
        print(f"[X] Error: El directori '{directori}' no existeix.", file=sys.stderr)
        return

    # 2. Obtenir i ordenar la llista de fitxers (s'exclouen les carpetes)
    fitxers = [f for f in os.listdir(directori) if os.path.isfile(os.path.join(directori, f))]
    fitxers.sort()  # Ordenem alfabèticament per mantenir un ordre consistent

    if not fitxers:
        print(f"[!] No s'han trobat fitxers a la carpeta '{directori}'.")
        return

    print(f"[*] S'han trobat {len(fitxers)} fitxers a '{directori}'.")
    print(f"[*] S'estan reanomenant amb el format: '{prefix}_" + "0" * digits + ".ext'...\n")

    # 3. Procés de reanomenat en dos passos per evitar conflictes si els noms ja coincideixen
    # Pas A: Reanomenar a noms temporals
    temporals = []
    for idx, nom_original in enumerate(fitxers):
        cami_original = os.path.join(directori, nom_original)
        extensio = os.path.splitext(nom_original)[1]  # Conserva l'extensió (.jpg, .png, etc.)
        
        nom_temp = f"__tmp_{idx}_{nom_original}"
        cami_temp = os.path.join(directori, nom_temp)
        
        os.rename(cami_original, cami_temp)
        temporals.append((cami_temp, extensio))

    # Pas B: Aplicar el nom final correlatiu
    comptador = 0
    for cami_temp, extensio in temporals:
        comptador += 1
        num_correlatiu = str(comptador).zfill(digits)  # Ex: 1 -> "001"
        nom_final = f"{prefix}_{num_correlatiu}{extensio}"
        cami_final = os.path.join(directori, nom_final)

        os.rename(cami_temp, cami_final)
        print(f" [✓] Reanomenat: {os.path.basename(cami_temp)} -> {nom_final}")

    print(f"\n[✓] Procés finalitzat amb èxit! {comptador} fitxers reanomenats.")

if __name__ == "__main__":
    # CONFIGURACIÓ:
    DIRECTORI = "./Dataset_final/Cardboard"  # Ruta a la teva carpeta
    NOM_SELECCIONAT = "desplas"    # Nom base que vols posar
    DIGITS_NUMERACIO = 3            # 3 digits -> 001, 002... (fórmula: zfill)

    reanomenar_directori(
        directori=DIRECTORI,
        prefix=NOM_SELECCIONAT,
        digits=DIGITS_NUMERACIO
    )