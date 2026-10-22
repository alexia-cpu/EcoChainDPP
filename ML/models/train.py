from ultralytics import YOLO

def main():
    # Indiquem on es troba el fitxer de configuració del model (model inicial d'on farem transferèncai de pesos)
    #model = YOLO("./YOLOmodels/yolo26n-cls.pt") #Per entrenar el model de 0
    model = YOLO("./YOLOmodels/yolo26n-cls_v1.1.pt")
    save_dir = "./trains/yolo26/26_V1.2"
    data = "./dataset_EcoChainDPP"
    name = "26_V1.2"
    epochs = 300
    batch = 256
    imgsz = 224
    save = True
    cache = False
    project = "EcochainDPP"
    workers = 2
    amp = True

    results = model.train(name = name, data = data, epochs = epochs, batch = batch, imgsz = imgsz, save = save, cache = cache,  project = project, workers = workers, amp = amp, save_dir = save_dir)
if __name__ == '__main__': #Per evitar que executi de forma infinita el codi quan es fan forks del procés pare.
    main()