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