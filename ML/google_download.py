#!/usr/bin/env python3
import os
import sys
from icrawler.builtin import BingImageCrawler

def descarregar_imatges_bing(
    cerca: str, 
    quantitat: int, 
    carpeta_desti: str = "imatges_descarregades",
    filtres: dict = None
):
    """
    Descarrega un nombre especificat d'imatges utilitzant el cercador Bing.
    
    :param cerca: Paraula o frase de cerca.
    :param quantitat: Nombre d'imatges a descarregar.
    :param carpeta_desti: Directori on es desaran les imatges.
    :param filtres: Diccionari opcional amb filtres (mida, tipus, llicència, etc.).
    """
    # 1. Crear la carpeta de destí si no existeix
    if not os.path.exists(carpeta_desti):
        os.makedirs(carpeta_desti)
        print(f"[+] S'ha creat la carpeta de destí: {carpeta_desti}")
    else:
        print(f"[*] La carpeta de destí ja existeix: {carpeta_desti}")

    print(f"[*] Iniciant la cerca i descàrrega de {quantitat} imatges a Bing per a: '{cerca}'...\n")

    # 2. Inicialitzar el crawler de Bing
    bing_crawler = BingImageCrawler(
        downloader_threads=4,               # Hils paral·lels per a descàrregues més ràpides
        storage={'root_dir': carpeta_desti}, # Directori on es guarden les imatges
        log_level='INFO'                    # Nivell de registre a la terminal ('INFO', 'WARNING', etc.)
    )

    # 3. Executar la cerca i descàrrega
    try:
        bing_crawler.crawl(
            keyword=cerca,
            max_num=quantitat,
            filters=filtres
        )
        print(f"\n[✓] Descàrrega finalitzada amb èxit!")
        print(f"[✓] Ubicació dels fitxers: {os.path.abspath(carpeta_desti)}")

    except Exception as e:
        print(f"\n[X] S'ha produït un error durant la descàrrega: {e}", file=sys.stderr)

if __name__ == "__main__":
    # CONFIGURACIÓ DE LA CERCA
    PARAULA_CLAU = "deodorant plastic"
    NOMBRE_IMATGES = 100
    DIRECTORI_DESTI = "desplas"

    # FILTRES OPCIONALS (Descomenta o modifica si en vols utilitzar):
    #
    # Mida: 'large', 'medium', 'small' o 'extralarge'
    # Tipus: 'photo', 'clipart', 'lineart', 'animated'
    # Llicència: 'creative-commons' o 'public-domain'
    #
    # FILTRES_EXEMPLE = {
    #     'type': 'photo',
    #     'size': 'large',
    #     'license': 'creative-commons'
    # }

    descarregar_imatges_bing(
        cerca=PARAULA_CLAU,
        quantitat=NOMBRE_IMATGES,
        carpeta_desti=DIRECTORI_DESTI,
        filtres=None  # Canvia per FILTRES_EXEMPLE si vols aplicar-los
    )