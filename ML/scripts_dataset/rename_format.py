#!/usr/bin/env python3
import os
import sys

def reanomenar_yolo_dataset(directori_arrel: str):
    """
    Recorre les carpetes 'train' i 'val' d'un dataset de classificació de YOLO
    i reanomena cada imatge amb el format: <numero>_<nom_de_la_classe>.<ext>
    
    :param directori_arrel: Ruta a la carpeta principal del dataset (ex: './dataset')
    """
    if not os.path.exists(directori_arrel):
        print(f"[X] Error: El directori '{directori_arrel}' no existeix.", file=sys.stderr)
        return

    splits = ["train", "val", "test"]
    total_reanomenats = 0

    print(f"[*] Processant el dataset YOLO a: {os.path.abspath(directori_arrel)}\n")

    for split in splits:
        cami_split = os.path.join(directori_arrel, split)
        
        if not os.path.exists(cami_split):
            print(f"[!] Avís: La carpeta '{split}' no s'ha trobat a '{directori_arrel}'. S'omet.")
            continue

        # Obtenir les subcarpetes corresponents a cada classe
        classes = [c for c in os.listdir(cami_split) if os.path.isdir(os.path.join(cami_split, c))]
        
        print(f"=== Processant Split: '{split}' ({len(classes)} classes trobades) ===")

        for nom_classe in sorted(classes):
            cami_classe = os.path.join(cami_split, nom_classe)
            
            # Obtenir només fitxers d'imatge vàlids
            fitxers = [
                f for f in os.listdir(cami_classe) 
                if os.path.isfile(os.path.join(cami_classe, f)) and not f.startswith('.')
            ]
            
            fitxers.sort()  # Ordenem alfabèticament per mantenir un ordre consistent

            if not fitxers:
                print(f"  [-] Classe '{nom_classe}': cap imatge trobada.")
                continue

            # Pas 1: Reanomenar a noms temporals per evitar col·lisions de noms existents
            temporals = []
            for idx, nom_original in enumerate(fitxers):
                cami_original = os.path.join(cami_classe, nom_original)
                extensio = os.path.splitext(nom_original)[1].lower()
                
                # Si no té extensió d'imatge reconeguda, assignem .png
                if not extensio or extensio not in ['.png', '.jpg', '.jpeg', '.webp']:
                    extensio = '.png'

                nom_temp = f"__tmp_{idx}_{nom_original}"
                cami_temp = os.path.join(cami_classe, nom_temp)
                
                os.rename(cami_original, cami_temp)
                temporals.append((cami_temp, extensio))

            # Pas 2: Aplicar el format final de YOLO: <num>_<nom_classe>.<ext>
            comptador_classe = 0
            for idx, (cami_temp, extensio) in enumerate(temporals, start=1):
                nom_final = f"{idx}_{nom_classe}{extensio}"
                cami_final = os.path.join(cami_classe, nom_final)

                os.rename(cami_temp, cami_final)
                comptador_classe += 1

            total_reanomenats += comptador_classe
            print(f"  [✓] Classe '{nom_classe}': {comptador_classe} imatges reanomenades.")

        print()

    print(f"[✓] Procés finalitzat amb èxit! Total d'imatges reanomenades: {total_reanomenats}")

if __name__ == "__main__":
    # Canvia aquesta ruta per la carpeta principal on tens 'train' i 'val'
    DIRECTORI_DATASET = "dataset_final"

    reanomenar_yolo_dataset(DIRECTORI_DATASET)