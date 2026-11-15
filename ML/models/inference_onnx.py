import numpy as np
import onnxruntime as ort


def fer_inferencia(ruta_model: str, dades_entrada: np.ndarray) -> list:
    # 1. Configura els proveïdors d'execució (CUDA si hi ha GPU, sinó CPU)
    proveidors = ["CUDAExecutionProvider", "CPUExecutionProvider"]

    # 2. Carrega el model i crea la sessió d'inferència
    sessio = ort.InferenceSession(ruta_model, providers=proveidors)

    # 3. Inspecciona automàticament els noms i formes (shapes) d'entrada i sortida
    entrada_info = sessio.get_inputs()[0]
    nom_entrada = entrada_info.name
    forma_esperada = entrada_info.shape
    tipus_esperat = entrada_info.type

    print(
        f"Entrada esperada -> Nom: '{nom_entrada}' | Forma: {forma_esperada} | Tipus: {tipus_esperat}"
    )

    # 4. Executa la inferència
    # El diccionari d'entrada ha de tenir la clau exacta del node d'entrada del model
    noms_sortides = [sortida.name for sortida in sessio.get_outputs()]
    resultats = sessio.run(noms_sortides, {nom_entrada: dades_entrada})

    return resultats


if __name__ == "__main__":
    MODEL_PATH = "./YOLOmodels/yolo26n-cls_v1.0.onnx"

    # EXEMPLE: Creem una dada sintètica (per ex. una imatge RGB de 224x224 amb batch_size=1)
    # Important: gairebé tots els models ONNX esperen float32 (no float64)
    dades_prova = np.random.randn(1, 3, 224, 224).astype(np.float32)

    try:
        prediccions = fer_inferencia(MODEL_PATH, dades_prova)

        # Agafem el primer tensor de sortida
        sortida_principal = prediccions[0]
        print(f"Forma de la sortida: {sortida_principal.shape}")

        # Si és un model de classificació, podem treure la classe amb més probabilitat/logit:
        classe_predita = np.argmax(sortida_principal, axis=-1)
        print(f"Classe predita: {classe_predita}")

    except Exception as e:
        print(f"Error durant la inferència: {e}")