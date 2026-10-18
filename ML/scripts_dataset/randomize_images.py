from pathlib import Path
import random

# Reemplaça 'ruta/de/la/teva/carpeta' per la carpeta real
DIRECTORI_IMATGES = Path("./dataset_final/plastic")  # Exemple de ruta relativa

# Extensions d'imatge suportades
EXTENSIIONS_VALIDES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff"}


def barrejar_i_reanomenar_imatges(directori: Path):
    if not directori.exists() or not directori.is_dir():
        print(f"Error: La carpeta '{directori}' no existeix.")
        return

    # 1. Obtenir tots els fitxers d'imatge de la carpeta
    fitxers = [
        f
        for f in directori.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSIIONS_VALIDES
    ]

    if not fitxers:
        print("No s'han trobat imatges a la carpeta.")
        return

    total = len(fitxers)
    print(f"S'han trobat {total} imatges. Barrejant...")

    # 2. Barrejar la llista d'imatges de forma aleatòria
    random.shuffle(fitxers)

    # Determinem el nombre de dits per al formatat (ex. 001, 002... si n'hi ha més de 100)
    num_digits = max(3, len(str(total)))

    # 3. Fase 1: Reanomenar a un nom temporal per evitar conflictes si ja existeixen fitxers numerats
    fitxers_temporals = []
    for idx, fitxer in enumerate(fitxers):
        ext = fitxer.suffix
        nom_temp = directori / f"__temp_{idx}{ext}"
        fitxer.rename(nom_temp)
        fitxers_temporals.append(nom_temp)

    # 4. Fase 2: Assignar el nom consecutiu final
    for idx, fitxer_temp in enumerate(fitxers_temporals, start=1):
        ext = fitxer_temp.suffix
        nou_nom = directori / f"{idx:0{num_digits}d}{ext}"
        fitxer_temp.rename(nou_nom)

    print("Imatges barrejades i reanomenades amb èxit!")


if __name__ == "__main__":
    barrejar_i_reanomenar_imatges(DIRECTORI_IMATGES)