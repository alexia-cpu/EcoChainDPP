# Dataset d'imatges

El directori `ML` conté el dataset preparat per a l'entrenament, els datasets
alternatius, els pesos dels models i els scripts auxiliars. El dataset principal
per a classificació és `dataset_final`, organitzat en tres particions:

```text
ML/
├── dataset_final/
│   ├── train/
│   │   ├── battery/
│   │   ├── cardboard/
│   │   ├── clothes/
│   │   ├── glass/
│   │   ├── metal/
│   │   └── plastic/
│   ├── val/
│   │   ├── battery/
│   │   ├── cardboard/
│   │   ├── clothes/
│   │   ├── glass/
│   │   ├── metal/
│   │   └── plastic/
│   └── test/
│       ├── battery/
│       ├── cardboard/
│       ├── clothes/
│       ├── glass/
│       ├── metal/
│       └── plastic/
├── datasets_alternatius/
├── models/
├── directory_rename.py
├── google_download.py
├── randomize_images.py
└── rename_format.py
```

Cada subdirectori de `train`, `val` i `test` conté les imatges de la classe
corresponent. Les classes són:

| Carpeta | Categoria |
| --- | --- |
| `battery` | Bateries |
| `cardboard` | Cartró |
| `clothes` | Roba |
| `glass` | Vidre |
| `metal` | Metall |
| `plastic` | Plàstic |

## Nombre d'imatges

Recompte actual de fotografies (`.jpg` i `.jpeg`) per classe i partició:

| Classe | `train` | `val` | `test` | Total |
| --- | ---: | ---: | ---: | ---: |
| `battery` | 7.020 | 878 | 877 | 8.775 |
| `cardboard` | 6.637 | 830 | 830 | 8.297 |
| `clothes` | 6.745 | 844 | 843 | 8.432 |
| `glass` | 8.808 | 1.101 | 1.101 | 11.010 |
| `metal` | 8.455 | 1.057 | 1.057 | 10.569 |
| `plastic` | 9.626 | 1.204 | 1.203 | 12.033 |
| **Total** | **47.291** | **5.914** | **5.911** | **59.116** |

## Noms i formats

Els noms segueixen el patró `<numero>_<classe>.<extensio>`, per exemple
`100_cardboard.jpg` o `13_glass.jpeg`. El prefix numèric és part del nom del
fitxer; la classe s'indica amb la subcarpeta. Les imatges tenen extensió `.jpg`
o `.jpeg`.

## Com s'han obtingut les imatges?

Les imatges procedeixen principalment d'altres datasets i de descàrregues
d'internet mitjançant l'script de web scraping `google_download.py`.

Els datasets es poden trobar en els següents links:
| Dataset | Link |
| --- | --- |
| `Garbage Classification` by Karan Solanki| https://www.kaggle.com/datasets/karansolanki01/garbage-classification |
| `Garbage classification` by Yash_Kangale20 | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |    
| `Waste Classification Data` by Sashaank Sekar | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |
| `Plastic Waste Image Dataset (Bottles, Bags, Cups)` by Yadav_Mohit | https://www.kaggle.com/datasets/yadavmohit04/plastic-multiclass-dataset |
| `Unified Waste Classification Dataset` by Siddhant Maji (i 4 persones més) | https://www.kaggle.com/datasets/siddhantmaji/unified-waste-classification-dataset/data |


# Entrenament dels models:

En aquest projecte utilitzarem el model de ML creat per `Ultralytics` sota el nom de YOLO (You Only Look Once). En concret utilitzarem els models que només incorporen els elements necessaris per fer classificació d'imatges (acabats en `-cls`). D'aquesta forma ens assegurem que el model no incorpora parts complexes que no utilitzarem en aquest projecte i que perjudicarien el rendiment del model en els dispositius edge.
## Instal·lació dels Drivers Nvidia:
Per tal d'entrenar el model cal assegurar-nos que tenim actualitzats els drivers de la nostra targeta gràfica (en el nostre cas una `Nvidia 3060Ti`). Donat que estem en un sistema `Linux` necessitarem instal·lar els últims drivers disponibles per assegurar compatibilitat amb el framework `CUDA`. Nosaltres hem instal·lat la versió `595.99.02-open`.
## Instal·lació de les llibreries necessàries:
Els models de ML que volem utilitzar s'executen sobre la llibreria de Pyorch, per tal cal instal·lar-la al nostre entorn virtual (`trainenv`) mitjançant la comanda:

`pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu126`

Tot seguit, cal instal·lar la llibreria d'Ultralytics, que ens proporciona funcions extres i simplificacions per executar i entrenar el model:

`pip install -U ultralytics`

A partir d'aquest punt, totes les comandes es troben dins de l'arxiu train.py, dins de la carpeta `models` conjuntament amb els models a entrenar.

Documentació del web oficial de Ultralytics:
    `https://docs.ultralytics.com/es/guides`

# Micelània:

Creació de l'arxiu requeriments.txt: python -m pip freeze > requirements.txt