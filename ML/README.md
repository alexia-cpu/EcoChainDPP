# Dataset d'imatges

> Versió del projecte: EcoChainDPP • classificació de residus

El directori `ML` concentra el dataset principal, els datasets alternatius, els models entrenats i els scripts auxiliars necessaris per a la preparació i validació del sistema de classificació.

El conjunt principal per a classificació és `dataset_final`, organitzat en tres particions: `train`, `val` i `test`.

---

## Visió general

### Estructura del dataset

```text
ML/
└── dataset_final/
    ├── train/
    │   ├── battery/
    │   ├── cardboard/
    │   ├── clothes/
    │   ├── glass/
    │   ├── metal/
    │   └── plastic/
    ├── val/
    │   ├── battery/
    │   ├── cardboard/
    │   ├── clothes/
    │   ├── glass/
    │   ├── metal/
    │   └── plastic/
    └── test/
        ├── battery/
        ├── cardboard/
        ├── clothes/
        ├── glass/
        ├── metal/
        └── plastic/
```

### Estructura de suport del projecte

```text
ML/
├── datasets_alternatius/
│   └── [datasets complementaris o versions alternatives del conjunt de dades]
├── models/
│   ├── YOLOmodels/
│   │   ├── yolo11n-cls.pt
│   │   ├── yolo26n-cls.pt
│   │   ├── yolo26n-cls_v1.0.pt
│   │   ├── yolo26n-cls_v1.1.pt
│   │   ├── yolo26n-cls_v1.2.pt
│   │   └── ...
│   ├── train.py
│   ├── predict.py
│   ├── test_val.py
│   ├── detect_corrupted.py
│   ├── trainenv/
│   ├── dataset_EcoChainDPP/
│   │   ├── train/
│   │   ├── val/
│   │   └── test/
│   └── val/
│       └── yolo26/
├── scripts_dataset/
│   ├── directory_rename.py
│   ├── google_download.py
│   ├── randomize_images.py
│   └── rename_format.py
├── EvaluationV1.1.png
├── lossV1.0.png
├── lossV1.1.png
├── README.md
└── requirements.txt
```

Aquesta estructura separa clarament:

- `datasets_alternatius`: versions complementàries o datasets de prova.
- `models`: scripts d'entrenament, inferència i validació, així com els pesos entrenats.
- `scripts_dataset`: eines per preparar, renombrar i normalitzar les imatges.
- `Evaluation*.png` i `loss*.png`: gràfics i resultats de validació i entrenament.
- `README.md`: documentació del directori `ML`.

Cada subdirectori de `train`, `val` i `test` conté les imatges de la classe corresponent.

### Categories del dataset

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


# Entrenament dels models

En aquest projecte s'utilitza el framework de `Ultralytics` amb models YOLO (You Only Look Once), i en particular les variants orientades a classificació d'imatges (`-cls`). Aquesta elecció permet mantenir un model lleuger i eficient per a execució en entorns edge o de baixa potència.

---

## 1. Preparació del entorn

### Instal·lació dels drivers NVIDIA

Per tal d'entrenar el model cal assegurar-nos que tenim actualitzats els drivers de la targeta gràfica (`Nvidia 3060Ti`). En un sistema Linux, és recomanable instal·lar la versió més recent disponible per garantir compatibilitat amb `CUDA`.

En aquest projecte s'ha utilitzat la versió `595.99.02-open`.

### Instal·lació de les llibreries necessàries

Els models de ML s'executen sobre `PyTorch`. Per instal·lar-ho al nostre entorn virtual (`trainenv`):

```bash
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu126
```

Tot seguit, s'instal·la la llibreria `Ultralytics`:

```bash
pip install -U ultralytics
```

A partir d'aquest moment, les comandes d'entrenament es troben dins de `train.py`, conjuntament amb els models i els pesos corresponents.

> Documentació oficial: `https://docs.ultralytics.com/es/guides`

---

## 2. Execució de l'entrenament

Per iniciar un entrenament, només cal indicar al fitxer `train.py` quin model s'utilitzarà com a base per a `transfer learning`.

---

## Genealogia dels models

Tots els models es troben dins de la carpeta `YOLOmodels`.

### `yolo26n-cls.pt`

Model origen. Model preentrenat per part de Ultralytics amb el dataset COCO. S'utilitza com a base per fer `transfer learning`, és a dir que aprofitem que ha après a "detectar" les característiques de les fotos. En concret, les capes `Backbone` es queden congelades (no es modifiquen, ja que són les que contenen els patrons de detecció). Només modifiquem els paràmetres de les capes superiors per tal que s'adaptin a les classes que volem detectar i aprenguin alguns dels patrons que tenen.

### `yolo26n-clsV1.0.pt`

Model resultat de l'entrenament de l'origen amb 100 epochs.

### `yolo26n-clsV1.1.pt`

Model resultat d'agafar `yolo26n-clsV1.0.pt` i passar-li 100 epochs més (fine tuning).

### `yolo26n-clsV1.2.pt`

Model resultant d'agafar `yolo26n-clsV1.0.pt` i passar-li 300 epochs més (fine tuning).

### `yolo26n-clsV1.3.pt`

Model resultant d'agafar `yolo26n-cls.pt` i passar-li 400 epochs.

# Avaluació dels models resultants:

Utilitzem l'script test_val.py i l'executem. En el moment en que l'executem el programa carrega el model (arxiu `.pt`) obtingut durant l'entrenament (en concret els pesos que han obtingut millors mètriques) i carrega imatges aleatòries del directori `test` del dataset. Aquestes imatges no les ha vist mai el model, per tant és impossible que hagi pogut aprendre a quina categoria pertanyen. El programa fa predir al model quines classe correspon a cada imatge i en fa un anàlisis dels resultats, retornant una sèrie de mètriques que a caontinuació avaluarem.

## Resultats dels models entrenats

A continuació es mostren les mètriques principals obtingudes en la fase d'avaluació dels models. L'objectiu és comparar la qualitat de la classificació i detectar si el model ha après correctament els patrons de cada categoria.

### Interpretació de les mètriques

- `TOP1 Accuracy`: percentatge de prediccions correctes en la primera opció del model.
- `TOP5 Accuracy`: percentatge de vegades que la classe correcta apareix entre les cinc opcions més probables.
- `Confusion Matrix`: matriu de confusió que mostra quines classes s'han confós entre si.
- `Loss`: valor d'error del model durant l'entrenament; com més baix millor.

### Comparativa resumida

| Model | Loss mínim | TOP1 Accuracy | TOP5 Accuracy | Estat |
| --- | ---: | ---: | ---: | --- |
| `yolo26-clsV1.0` | 0.01746 | 0.9844 | 0.9998 | Primera versió |
| `yolo26-clsV1.1` | 0.0187 | 0.9844 | 0.9998 | Enpitjora resultats |
| `yolo26-clsV1.2` | 0.01275 | 0.9788 | 0.9998 | Pitjors resultats que el seu germà |
| `yolo26-clsV1.3` | 0.13696 | 0.9726 | 1.0000 | Abortat en no haber millora a l'època 176 |

### yolo26-clsV1.0

Aquest model representa la primera versió entrenada sobre el dataset preparat. La pèrdua mínima registrada durant l'entrenament va ser de `0.01746`, cosa que indica una convergència estable en les primeres 100 èpoques.

- `Èpoques`: 100
- `Loss mínim`: 0.01746

<p align="center">
  <img src="./models/trains/yolo26/26_V1.0/results.png" alt="Loss V1.0" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.0</strong></p>
<p align="center">La pèrdua disminueix de manera estable durant l'entrenament, indicant una convergència bona i progressiva.</p>

<p align="center">
  <img src="./models/trains/yolo26/26_V1.0/EvaluationV1.0.png" alt="Mètriques V1.0" width="680" />
</p>

<p align="center"><strong>Mètriques de validació — V1.0</strong></p>
<p align="center">Resum de precisió i rendiment del model sobre el conjunt de validació.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.0/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.0" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.0</strong></p>
<p align="center">La majoria de prediccions es concentren a la diagonal, cosa que indica bona classificació entre classes.</p>

### yolo26-clsV1.1

- `Èpoques`: 100
- `Loss mínim`: 0.0187
- `TOP1 Accuracy`: 0.9844
- `TOP5 Accuracy`: 0.9998

Ha patit `Overfitting` les epoch de més que li hem donat només li han servit per memoritzar millor el dataset i no ha pogut genneralitzar caracterísitiques de les classes.

<p align="center">
  <img src="./models/trains/yolo26/26_V1.1/results.png" alt="Loss V1.1" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.1</strong></p>
<p align="center">La corba de pèrdua mostra un entrenament estable i una reducció important de l'error durant les epochs.</p>

<p align="center">
  <img src="./models/trains/yolo26/26_V1.1/EvaluationV1.1.png" alt="Mètriques V1.1" width="680" />
</p>

<p align="center"><strong>Mètriques de validació — V1.1</strong></p>
<p align="center">El model obté una precisió molt elevada, amb TOP1 i TOP5 gairebé totals.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.1/run/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.1" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.1</strong></p>
<p align="center">La matriu evidencia que les prediccions correctes dominen la diagonal i les confusions entre classes són molt baixes.</p>

### yolo26-clsV1.2

- `Èpoques`: 300
- `Loss mínim`: 0.01275
- `TOP1 Accuracy`: 0.9788
- `TOP5 Accuracy`: 0.9998

Malgrat millorar el Loss, veiem que el model no ha sigut capaç d'extreure millors patrons i s'ha dedicata amemoritzar les imatges del dataset (quan surt del dataset no és capaç d'extreure millors característiques). La versió 1.0 segueix sent més fiable que aquesta.

<p align="center">
  <img src="./models/trains/yolo26/26_V1.2/results.png" alt="Loss V1.2" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.2</strong></p>
<p align="center">Representa l'evolució de l'error durant l'entrenament i el refinament del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.2/Evaluation_v1.2.png" alt="Mètriques V1.2" width="680" />
</p>

<p align="center"><strong>Mètriques de validació — V1.2</strong></p>
<p align="center">S'estan validant les mètriques finals per confirmar la millora respecte a versions anteriors.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.2/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.2" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.2</strong></p>
<p align="center">La matriu mostra les principals confusions observades i ajuda a identificar possibles millores posteriors.</p>

### yolo26-clsV1.3

- `Èpoques`: 400
- `Loss mínim`: 0.13696
- `TOP1 Accuracy`: 0.9726
- `TOP5 Accuracy`: 1.0000


<p align="center">
  <img src="./models/trains/yolo26/26_V1.3/results.png" alt="Loss V1.3" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.3</strong></p>
<p align="center">Representa l'evolució de l'error durant l'entrenament i el refinament del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.3/Evaluation_v1.3.png" alt="Mètriques V1.3" width="680" />
</p>

<p align="center"><strong>Mètriques de validació — V1.3</strong></p>
<p align="center">Increment del TOP-5 Accuracy, però emitojora el TOP-1</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.3/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.3" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.3</strong></p>
<p align="center">La matriu mostra les principals confusions observades i ajuda a identificar possibles millores posteriors.</p>

### Elecció del model final:

Donat que les versions v1.1 i v1.2 han patit overfitting i que la versió v1.3 ha patit d'estancament en l'entrenament i no ha sigut capaç d'extreure tantes característiques com els seus germans, la versió que millor rendiment té és la primera (v1.0). Es considera que tot i que no és perfecte, la seva taxa de loss és més que suficient pel prototip que volem implementar i les taxes d'avaluació TOP-1 i TOP-5 (menys important) són també excel·lents. Si es volgués millorar el rendiment del model es planteja dues opcions:

  - Opció 1: Augmentar les dades del dataset en les classes que més confón el model (no viable)
  - Opció 2: Canviar de model i escollir una versió superior de YOLO (la versio `s`, per exemple). Es planteja fer proves en un futur si es troba temps i si el model no és massa pesat per poder-se executar en un dispositiu mòbil.

# Quantització:

Per tal de poder executar el model de classificació a dispositius d'Edge (mòbils) necessitem que els pesos del model siguin mé petits. Això és necessari ja que de no ser així, els pesos actuals del model (32 bits) no hi cabrien dins de les memòries i instruccions de les GPUs i TPUs dels smartphones, fent que s'hagués de relegar tota la feina d'inferència a la CPU. Aleshores el temps d'inferència augmentaria exponencialment, fent gairebé inviable poder fer inferència.

Per tal de quantitzar el model (pasar de nombres de 32 bits a 8 bits) només cal executar la funció `export` ja inclosa dins del paquet YOLO.

Donat que estem reduin els números de pesos, perdem una mica de precisió en el nou model. Per intentar reduir al màxim aquesta pèrdua proporcionem a la funció el dataset d'entrenament. D'aquesta forma, la mateixa funió pot anar calibrant-se i esbrinant quins valors s'adequen millor al nou límit màxim de valor de pes.

El model resultant està exportat a una llibreria anomenada TFLite. Aquesta llibreria és de Google i està especialitzada per executar ML en entorns d'Edge Computing.

Per comporovar les pèrdues que ha tingut el model, executem test_quantitzation.py, on tornem a còrrer un procés d'avaluació del model resultant. Aquí els resultats:

### yolo26n-cls_v1.0_int8.tflite

- `TOP1 Accuracy`: 0.9829
- `TOP5 Accuracy`: 0.9986

# Micelània:

Creació de l'arxiu requeriments.txt: python -m pip freeze > requirements.txt