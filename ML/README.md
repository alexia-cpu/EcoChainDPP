# Aprenentatge automàtic (ML)

> EcoChainDPP · Classificació de residus

El directori `ML` conté el conjunt de dades utilitzat per al projecte, els scripts d’entrenament i inferència, els models entrenats i les eines auxiliars per preparar i validar el sistema de classificació.

El conjunt principal és `models/dataset_EcoChainDPP`, organitzat en tres particions: `train`, `val` i `test`.

---

## Visió general

### Estructura del repositori ML

```text
ML/
├── README.md
├── models/
│   ├── dataset_EcoChainDPP/
│   │   ├── train/{battery, cardboard, clothes, glass, metal, plastic}/
│   │   ├── val/{battery, cardboard, clothes, glass, metal, plastic}/
│   │   └── test/{battery, cardboard, clothes, glass, metal, plastic}/
│   ├── YOLOmodels/
│   │   ├── *.pt
│   │   ├── *.onnx
│   │   └── *.tflite
│   ├── trains/yolo26/
│   │   ├── 26_V1.0/
│   │   ├── 26_V1.1/
│   │   ├── 26_V1.2/
│   │   ├── 26_V1.3/
│   │   ├── 26s_V1.4/
│   │   └── 26s_V1.5/
│   ├── val/yolo26/
│   │   ├── 26_V1.0/
│   │   ├── 26_V1.1/
│   │   ├── 26_V1.2/
│   │   ├── 26_V1.3/
│   │   ├── 26s_V1.4/
│   │   └── 26s_V1.5[_quantize16]/
│   ├── runs/classify/trains/yolo26/
│   ├── train.py
│   ├── predict.py
│   ├── inference_ultralytics.py
│   ├── inference_onnx.py
│   ├── export.py
│   ├── test_val.py
│   ├── test_quantitzation.py
│   ├── detect_corrupted.py
│   └── requirements.txt
├── scripts_dataset/
│   ├── directory_rename.py
│   ├── google_download.py
│   ├── randomize_images.py
│   └── rename_format.py
```

Dins del directori podem trobar també els següents arxius:

- `models/dataset_EcoChainDPP`: conjunt principal de dades, partit en entrenament, validació i prova.
- `models/YOLOmodels`: pesos originals i exportats del model en formats PyTorch (`.pt`), ONNX i TFLite.
- `models/trains`: registres i mètriques generats durant els entrenaments.
- `models/val`: informes d’avaluació, matrius de confusió i exemples de classificació.
- `models/runs`: execucions auxiliars registrades per Ultralytics.
- `models/*.py`: scripts d’entrenament, predicció, exportació, inferència i validació.
- `scripts_dataset`: eines per preparar, reanomenar i normalitzar les imatges.
- `README.md`: documentació del directori `ML`.

Cada subdirectori de `train`, `val` i `test` conté les imatges de la classe corresponent.

### Categories

| Directori | Categoria |
| --- | --- |
| `battery` | Bateries |
| `cardboard` | Cartró |
| `clothes` | Roba |
| `glass` | Vidre |
| `metal` | Metall |
| `plastic` | Plàstic |

## Nombre d’imatges

Recompte actual d’imatges (`.jpg` i `.jpeg`) per classe i partició:

| Classe | `train` | `val` | `test` | Total |
| --- | ---: | ---: | ---: | ---: |
| `battery` | 7.020 | 878 | 877 | 8.775 |
| `cardboard` | 6.637 | 830 | 830 | 8.297 |
| `clothes` | 6.745 | 844 | 843 | 8.432 |
| `glass` | 8.808 | 1.101 | 1.101 | 11.010 |
| `metal` | 8.455 | 1.057 | 1.057 | 10.569 |
| `plastic` | 9.626 | 1.204 | 1.203 | 12.033 |
| **Total** | **47.291** | **5.914** | **5.911** | **59.116** |

## Noms i formats dels fitxers

Els noms segueixen el patró `<numero>_<classe>.<extensio>`, per exemple
`100_cardboard.jpg` o `13_glass.jpeg`. El prefix numèric forma part del nom del
fitxer, mentre que la classe s’indica amb el subdirectori. Les imatges tenen
extensió `.jpg` o `.jpeg`.

## Origen de les imatges

Les imatges provenen principalment d’altres conjunts de dades i de descàrregues
d’internet fetes amb l’script de web scraping `google_download.py`.

Els conjunts de dades originals es poden consultar aquí:

| Conjunt de dades | Enllaç |
| --- | --- |
| `Garbage Classification`, de Karan Solanki | https://www.kaggle.com/datasets/karansolanki01/garbage-classification |
| `Garbage classification`, de Yash_Kangale20 | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |
| `Waste Classification Data`, de Sashaank Sekar | https://www.kaggle.com/datasets/yashkangale20/garbage-classification/data |
| `Plastic Waste Image Dataset (Bottles, Bags, Cups)`, de Yadav_Mohit | https://www.kaggle.com/datasets/yadavmohit04/plastic-multiclass-dataset |
| `Unified Waste Classification Dataset`, de Siddhant Maji i quatre col·laboradors | https://www.kaggle.com/datasets/siddhantmaji/unified-waste-classification-dataset/data |


## Entrenament dels models

En aquest projecte s’utilitza el framework `Ultralytics` amb models YOLO (You Only Look Once), concretament les variants de classificació d’imatges (`-cls`). Aquesta opció permet disposar d’un model lleuger i eficient per executar-lo en dispositius edge o de baixa potència.

---

### 1. Preparació de l’entorn

#### Instal·lació dels controladors NVIDIA

Per entrenar el model, cal tenir actualitzats els controladors de la targeta gràfica (`NVIDIA 3060 Ti`). En un sistema Linux, és recomanable instal·lar-ne la versió més recent disponible per garantir la compatibilitat amb `CUDA`.

En aquest projecte s’ha utilitzat la versió `595.99.02-open`.

#### Instal·lació de les biblioteques necessàries

Els models de ML s’executen amb `PyTorch`. Per instal·lar-lo a l’entorn virtual (`trainenv`):

```bash
pip3 install torch torchvision --index-url https://download.pytorch.org/whl/cu126
```

A continuació, instal·leu la biblioteca `Ultralytics`:

```bash
pip install -U ultralytics
```

Les ordres d’entrenament es defineixen a `train.py`, juntament amb la configuració dels models i els pesos corresponents.

> Documentació oficial: `https://docs.ultralytics.com/es/guides`

---

### 2. Execució de l’entrenament

Per iniciar un entrenament, indiqueu a `train.py` quin model s’utilitzarà com a base per aplicar `transfer learning`.

### Genealogia dels models

Tots els models es troben al directori `YOLOmodels`.

### `yolo26n-cls.pt`

Model d’origen preentrenat per Ultralytics amb el conjunt de dades COCO. S’utilitza com a base per fer `transfer learning`: aprofitem les característiques que ja ha après a reconèixer. En concret, les capes `Backbone` es mantenen congelades (no es modifiquen), mentre que s’ajusten els paràmetres de les capes superiors perquè s’adaptin a les classes del projecte.

### `yolo26n-clsV1.0.pt`

Resultat d’entrenar el model d’origen durant 100 èpoques.

### `yolo26n-clsV1.1.pt`

Resultat de continuar l’entrenament de `yolo26n-clsV1.0.pt` durant 100 èpoques més (ajust fi o *fine-tuning*).

### `yolo26n-clsV1.2.pt`

Resultat de continuar l’entrenament de `yolo26n-clsV1.0.pt` durant 300 èpoques més (ajust fi o *fine-tuning*).

### `yolo26n-clsV1.3.pt`

Resultat d’entrenar `yolo26n-cls.pt` durant 400 èpoques.

### `yolo26s-clsV1.4.pt`

Resultat d’entrenar `yolo26s-cls.pt` durant 300 èpoques i abortar el l'entrenament per falta de millora.

### `yolo26s-clsV1.5.pt`

Resultat d’entrenar `yolo26s-cls.pt` durant 80 èpoques sense cap error i millorant a cada època.


## Avaluació dels models

Per avaluar els models, executeu l’script `test_val.py`. El programa carrega el model (`.pt`) obtingut durant l’entrenament —concretament, els pesos amb les millors mètriques— i selecciona imatges del directori `test`. Aquestes imatges no s’han utilitzat per entrenar el model, de manera que permeten avaluar-ne la capacitat de generalització. L’script prediu la classe de cada imatge i retorna diverses mètriques, que s’expliquen a continuació.

### Resultats dels models entrenats

A continuació es mostren les mètriques principals obtingudes durant l’avaluació. L’objectiu és comparar la qualitat de la classificació i comprovar si el model ha après els patrons de cada categoria.

### Interpretació de les mètriques

- `TOP1 Accuracy`: proporció de prediccions en què la primera opció del model és correcta.
- `TOP5 Accuracy`: proporció de casos en què la classe correcta apareix entre les cinc opcions més probables.
- `Confusion Matrix`: matriu de confusió que mostra quines classes es confonen entre si.
- `Loss`: valor de pèrdua del model durant l’entrenament; com més baix, millor.

### Comparativa resumida

| Model | Loss mínim | TOP1 Accuracy | TOP5 Accuracy | Estat |
| --- | ---: | ---: | ---: | --- |
| `yolo26n-clsV1.0` | 0.01746 | 0.9844 | 0.9998 | Primera versió |
| `yolo26n-clsV1.1` | 0.0187 | 0.9844 | 0.9998 | El resultat empitjora |
| `yolo26n-clsV1.2` | 0.01275 | 0.9788 | 0.9998 | Resultats inferiors a la V1.0 |
| `yolo26n-clsV1.3` | 0.13696 | 0.9726 | 1.0000 | Aturat per manca de millora a l’època 176 |
| `yolo26s-clsV1.4` | 0.07847 | 0.97903 | 0.99949 | Primera prova amb el model de mida `s`; aturat per manca de millores substancials respecte del model `n` |
| `yolo26s-clsV1.5` | 0.0051 | 0.98072 | 0.99966 | Entrenat amb l’optimitzador AdamW |

### yolo26n-clsV1.0

Aquest model és la primera versió entrenada amb el conjunt de dades preparat. La pèrdua mínima registrada va ser de `0.01746`, cosa que indica una convergència estable durant les primeres 100 èpoques.

- `Èpoques`: 100
- `Loss mínim`: 0.01746

<p align="center">
  <img src="./models/trains/yolo26/26_V1.0/results.png" alt="Loss V1.0" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.0</strong></p>
<p align="center">La pèrdua disminueix de manera estable durant l’entrenament, cosa que indica una convergència progressiva.</p>

<p align="center">
  <img src="./models/trains/yolo26/26_V1.0/EvaluationV1.0.png" alt="Mètriques V1.0" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.0</strong></p>
<p align="center">Resum de la precisió i el rendiment del model sobre el conjunt d’avaluació.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.0/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.0" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.0</strong></p>
<p align="center">La majoria de les prediccions es concentren a la diagonal, cosa que indica una bona classificació.</p>

### yolo26n-clsV1.1

- `Èpoques`: 100
- `Loss mínim`: 0.0187
- `TOP1 Accuracy`: 0.9844
- `TOP5 Accuracy`: 0.9998

El model presenta sobreajustament (*overfitting*): les èpoques addicionals han afavorit la memorització del conjunt d’entrenament, sense millorar la generalització dels patrons de les classes.

<p align="center">
  <img src="./models/trains/yolo26/26_V1.1/results.png" alt="Loss V1.1" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.1</strong></p>
<p align="center">La corba mostra una reducció important de l’error durant l’entrenament.</p>

<p align="center">
  <img src="./models/trains/yolo26/26_V1.1/EvaluationV1.1.png" alt="Mètriques V1.1" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.1</strong></p>
<p align="center">El model obté una precisió molt elevada, amb valors de TOP1 i TOP5 gairebé perfectes.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.1/run/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.1" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.1</strong></p>
<p align="center">Les prediccions correctes predominen a la diagonal i les confusions entre classes són escasses.</p>

### yolo26n-clsV1.2

- `Èpoques`: 300
- `Loss mínim`: 0.01275
- `TOP1 Accuracy`: 0.9788
- `TOP5 Accuracy`: 0.9998

Tot i que la pèrdua millora, el model no ha après patrons que es tradueixin en un millor rendiment i sembla haver memoritzat les imatges del conjunt d’entrenament. La versió 1.0 continua sent més fiable.

<p align="center">
  <img src="./models/trains/yolo26/26_V1.2/results.png" alt="Loss V1.2" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.2</strong></p>
<p align="center">Evolució de la pèrdua durant l’entrenament i l’ajust del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.2/Evaluation_v1.2.png" alt="Mètriques V1.2" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.2</strong></p>
<p align="center">Resultats de l’avaluació final del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.2/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.2" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.2</strong></p>
<p align="center">La matriu mostra les principals confusions i ajuda a identificar possibles millores.</p>

### yolo26n-clsV1.3

- `Èpoques`: 400
- `Loss mínim`: 0.13696
- `TOP1 Accuracy`: 0.9726
- `TOP5 Accuracy`: 1.0000


<p align="center">
  <img src="./models/trains/yolo26/26_V1.3/results.png" alt="Loss V1.3" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.3</strong></p>
<p align="center">Evolució de la pèrdua durant l’entrenament i l’ajust del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.3/Evaluation_v1.3.png" alt="Mètriques V1.3" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.3</strong></p>
<p align="center">Millora el TOP-5, però empitjora el TOP-1.</p>

<p align="center">
  <img src="./models/val/yolo26/26_V1.3/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.3" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.3</strong></p>
<p align="center">La matriu mostra les principals confusions i ajuda a identificar possibles millores.</p>

### yolo26s-clsV1.4

- `Èpoques`: 300 (165 efectives)
- `Loss mínim`: 0.07847
- `TOP1 Accuracy`: 0.97886
- `TOP5 Accuracy`: 0.99949

Tot i haver passat a un model amb més paràmetres (versió `s`), el rendiment no millora respecte de les versions anteriors. L’entrenament s’atura perquè l’aprenentatge s’estanca i es descarta aquesta versió com a model final.

<p align="center">
  <img src="./models/trains/yolo26/26s_V1.4/results.png" alt="Loss V1.4" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.4</strong></p>
<p align="center">Evolució de la pèrdua durant l’entrenament i l’ajust del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26s_V1.4/Evaluation_v1.4.png" alt="Mètriques V1.4" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.4</strong></p>
<p align="center">Resultats de l’avaluació del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26s_V1.4/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.4" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.4</strong></p>
<p align="center">La matriu mostra les principals confusions i ajuda a identificar possibles millores.</p>


### yolo26s-clsV1.5

- `Èpoques`: 80
- `Loss mínim`: 0.0051
- `TOP1 Accuracy`: 0.9844
- `TOP5 Accuracy`: 1.000

Segon model entrenat a partir del model preentrenat d’Ultralytics (YOLO26s-cls). S’ha forçat l’ús de l’optimitzador AdamW, que actualitza els pesos de manera diferent de l’SGD utilitzat anteriorment. El canvi d’optimitzador ha permès millorar els resultats fins a obtenir valors gairebé perfectes. Tot i haver utilitzat menys èpoques que en altres entrenaments, el model ha assolit molt bons resultats.

<p align="center">
  <img src="./models/trains/yolo26/26s_V1.5/26s_V1.5_fase1-4/results.png" alt="Loss V1.5" width="500" />
</p>

<p align="center"><strong>Gràfica de pèrdua — V1.5</strong></p>
<p align="center">Evolució de la pèrdua durant l’entrenament i l’ajust del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26s_V1.5/Evaluation_v1.5.png" alt="Mètriques V1.5" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.5</strong></p>
<p align="center">Resultats de l’avaluació del model.</p>

<p align="center">
  <img src="./models/val/yolo26/26s_V1.5/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.5" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.5</strong></p>
<p align="center">La matriu mostra les principals confusions i ajuda a identificar possibles millores.</p>

### Elecció del model final

Inicialment, es va escollir la V1.0 perquè les versions V1.1 i V1.2 presentaven sobreajustament i la V1.3 s’estancava durant l’entrenament. Tot i no ser perfecta, la seva pèrdua i les mètriques TOP-1 i TOP-5 es consideraven suficients per al prototip. Per millorar el rendiment, es van plantejar dues opcions:

1. Augmentar les dades de les classes que el model confon més (opció no viable).
2. Provar una versió superior de YOLO, com ara la `s`, sempre que la mida del model permeti executar-lo en un dispositiu mòbil.

En una segona iteració, com que les proves no van assolir els resultats esperats, es va entrenar una versió superior (`s`). La YOLO26s-cls_V1.5 va proporcionar els millors resultats i no va mostrar indicis de sobreajustament. Una possible explicació és que les 80 èpoques no van ser suficients perquè el model memoritzés les imatges i, per tant, va poder aprendre’n característiques més generals. En un principi esperèvem que el rendiment en el dispositiu objectiu (edge) fos bastant lent i poc eficient, però després de fer proves hem vist que no s'aprecia pràcticament diferència de rendiment entre les versions `n` i les versions `s`. No obstant això, en quant a rendiment de classificació si que s'aprecien millores bastant importants. 

A partir d'aquest punt es planteja que per millorar la detecció es plantegi utilitzar un model superior del model YOLO. Si bé hi ha la possibilitat que el rendiment ja no sigui acceptable, creiem que provar-ho seria un dels principals punts de millora. També es pot plantejar ampliar el dataset amb imatges més variades i a poguer ser amb més imatges reals amb iluminacions, tipologies d'envasos i perspectives diferents a les que ja estan incorporades dins del dataset.

## Quantització

Per executar el model de classificació en dispositius edge (com ara mòbils), cal reduir la mida dels pesos. Sense aquesta reducció, els pesos actuals de 32 bits poden limitar l’execució en les GPU i TPU dels telèfons intel·ligents i fer que la inferència s’hagi de delegar a la CPU, amb l’augment consegüent del temps de processament.

Per quantitzar el model (passar de nombres de 32 bits a 16 bits), només cal executar la funció `export` inclosa al paquet YOLO.

Com que es redueix la precisió numèrica dels pesos, el model pot perdre una mica de precisió. Per minimitzar aquesta pèrdua, es proporciona a la funció el conjunt d’entrenament, que permet calibrar els valors per adaptar-los al nou límit.

El model resultant s’exporta en format ONNX (Open Neural Network Exchange), un format obert que permet exportar i executar models de diversos frameworks, entre els quals hi ha `PyTorch`. En concret, s’utilitza ONNX Runtime Web perquè el navegador pugui executar el model directament al dispositiu edge, sense enviar les imatges a un servidor central.

Inicialment, es preveia quantitzar el model a INT8. Els models amb pesos INT8 són lleugers i adequats per a dispositius amb recursos limitats, com els telèfons que executen EcoChainDPP, però aquesta reducció de mida pot disminuir la capacitat de reconeixement d’imatges. Es va optar per INT16 com a terme intermedi entre INT8 i els pesos originals de 32 bits: redueix la mida i el cost computacional sense comprometre tant el rendiment del model.

Per comprovar la pèrdua de rendiment, executeu `test_quantitzation.py` per avaluar el model resultant. Aquests són els resultats:

## yolo26s-cls_v1.5_quantize16.onnx

- `Quantització`: INT16
- `TOP1 Accuracy`: 0.9846
- `TOP5 Accuracy`: 1.000

<p align="center">
  <img src="./models/val/yolo26/26s_V1.5_quantize16/Evaluation_v1.5_quant.png" alt="Mètriques V1.5_quantize16" width="680" />
</p>

<p align="center"><strong>Mètriques d’avaluació — V1.5 quantitzat</strong></p>
<p align="center">Resultats de l’avaluació del model quantitzat.</p>

<p align="center">
  <img src="./models/val/yolo26/26s_V1.5_quantize16/confusion_matrix.png" alt="Confusion matrix yolo26-clsV1.5_quantize16" width="620" />
</p>

<p align="center"><strong>Matriu de confusió — V1.5 quantitzat</strong></p>
<p align="center">La matriu mostra les principals confusions i ajuda a identificar possibles millores.</p>

En comparació amb el model base, no s’hi aprecia una pèrdua de capacitat de classificació. El valor TOP1 és lleugerament superior, tot i que aquesta diferència podria ser deguda a l’atzar.


<p align="center">
  <img src="./models/val/yolo26/26s_V1.5_quantize16/val_batch0_pred.jpg" alt="Exemple de foto classificada amb yolo26-clsV1.5_quantize16" width="620" />
</p>

<p align="center"><strong>Exemple de classificació amb el model quantitzat</strong></p>
<p align="center">El model classifica la imatge amb una precisió elevada.</p>

## Integració amb l’aplicació web

L’objectiu és incorporar el model de ML al frontend de l’aplicació web. D’aquesta manera, els nodes centrals d’EcoChainDPP no han de proporcionar la potència de càlcul necessària per classificar les imatges i, a més, aquestes no surten del dispositiu de l’usuari, cosa que millora la privadesa.

Com s’ha esmentat, l’aplicació web utilitza ONNX Runtime Web, una biblioteca que permet executar models de ML als navegadors. També s’intenta executar el model a la GPU del dispositiu mitjançant WebGPU, una tecnologia per fer càlculs d’alt rendiment al navegador. Per mantenir la compatibilitat amb dispositius i navegadors antics, s’ha habilitat una alternativa que executa el model a la CPU mitjançant WASM (WebAssembly).

Durant les proves de l’aplicació es va detectar lentitud en accedir a la secció de ML i esperar el resultat de la classificació. La demora es devia a la descàrrega del model des del servidor central fins al dispositiu. Per solucionar-ho, s’ha implementat una memòria cau local del model i s’inicia la descàrrega en iniciar la sessió, de manera que el model ja estigui disponible quan calgui classificar una imatge. També s’han estudiat altres opcions per accelerar la classificació, com ara carregar prèviament el model a la memòria. Tanmateix, s’ha considerat que les mesures actuals ofereixen un rendiment suficient.

La integració del model de ML a l’aplicació web es troba als fitxers `YoloModelPreloader.tsx`, `useYoloClassifier.ts`, `classifier.ts` i `PointScanner.tsx`.