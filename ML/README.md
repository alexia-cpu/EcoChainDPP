# Dataset d'imatges

Les imatges de `dataset_final` estan organitzades per a una tasca de
classificació de residus. La carpeta `train` conté les imatges d'entrenament i
`val` les imatges de validació. Dins de cadascuna, cada subcarpeta identifica la
classe de les imatges que conté:

```text
dataset_final/
├── train/
│   ├── cardboard/
│   ├── clothes/
│   ├── glass/
│   ├── metal/
│   └── plastic/
└── val/
    ├── cardboard/
    ├── clothes/
    ├── glass/
    ├── metal/
    └── plastic/
```

Per tant, la categoria d'una imatge ve determinada per la carpeta on es troba.
Les classes són:

| Carpeta | Categoria |
| --- | --- |
| `cardboard` | Cartró |
| `clothes` | Roba |
| `glass` | Vidre |
| `metal` | Metall |
| `plastic` | Plàstic |

## Nombre d'imatges

Aquest és el recompte actual de fitxers a cada carpeta:

| Classe | `train` | `val` | Total |
| --- | ---: | ---: | ---: |
| `cardboard` | 891 | 222 | 1.113 |
| `clothes` | 346 | 86 | 432 |
| `glass` | 2.408 | 602 | 3.010 |
| `metal` | 2.056 | 513 | 2.569 |
| `plastic` | 3.227 | 806 | 4.033 |
| **Total** | **8.928** | **2.229** | **11.157** |

## Noms i formats

Els noms segueixen el patró `<numero>_<classe>.<extensio>`, per exemple
`100_cardboard.jpg` o `13_glass.jpeg`. El prefix numèric és part del nom del
fitxer; la classe s'indica amb la subcarpeta. Les imatges actuals tenen extensió
`.jpg` o `.jpeg`.

## Com s'han obtingut les imatges?

Les imatges procedeixen principalment de dosprincipals fonts: Altres datasets que hem trobat i imatges descarregades d'internet mitjançant eines de web scrapping (continguda a l'arxiu `google_download.py`).

Els datasets es poden trobar en els següents links:
| Dataset | Link |
| --- | --- |
| `Garbage Classification` by Karan Solanki| https://www.kaggle.com/datasets/karansolanki01/garbage-classification |
| `Garbage classification` by Yash_Kangale20 | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |    
| `Waste Classification Data` by Sashaank Sekar | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |
| `Plastic Waste Image Dataset (Bottles, Bags, Cups)` by Yadav_Mohit | https://www.kaggle.com/datasets/yadavmohit04/plastic-multiclass-dataset |
| `Unified Waste Classification Dataset` by Siddhant Maji (i 4 persones més) | https://www.kaggle.com/datasets/siddhantmaji/unified-waste-classification-dataset/data |
