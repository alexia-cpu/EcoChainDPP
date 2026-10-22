import os
import cv2
from pathlib import Path

dataset_dir = Path("./dataset_EcoChainDPP")

print("Comprovant la integritat de les imatges...")
corrupted_files = []

# Revisa totes les imatges del dataset
for img_path in dataset_dir.rglob("*"):
    if img_path.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp", ".bmp"]:
        img = cv2.imread(str(img_path))
        if img is None or img.size == 0:
            print(f"[IMATGE CORRUPTA O BUIDA]: {img_path}")
            corrupted_files.append(img_path)

print(f"\nS'han trobat {len(corrupted_files)} imatges defectuoses.")

# Opcional: Eliminar-les automàticament
#for file in corrupted_files:
    #file.unlink()