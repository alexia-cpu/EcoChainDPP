from ultralytics import YOLO

def main():
    # Indiquem on es troba el fitxer de configuració del model (model inicial d'on farem transferèncai de pesos)
    #model = YOLO("./YOLOmodels/yolo26n-cls.pt") #Per entrenar el model de 0
    model = YOLO("./YOLOmodels/yolo26s-cls.pt")
    #save_dir = "./trains/yolo26/26s_V1.5"
    data = "./dataset_EcoChainDPP"
    name = "26s_V1.5_fase1"
    epochs = 80
    batch = 256
    imgsz = 224
    save = True
    cache = False
    project = "./trains/yolo26/26s_V1.5"
    workers = 2
    erasing=0.1
    patience=20
    auto_augment="randaugment"
    amp = True
    cos_lr=True
    lr0=0.001
    weight_decay=0.0005
    #batch=-1
    optimizer="AdamW"
    warmup_epochs=3

    model.train(name = name, data = data, epochs = epochs, batch = batch, imgsz = imgsz, save = save, cache = cache,  project = project, workers = workers, amp = amp,
                          erasing=erasing, patience=patience, auto_augment=auto_augment, cos_lr=cos_lr, lr0=lr0, weight_decay=weight_decay, optimizer=optimizer, warmup_epochs=warmup_epochs)
if __name__ == '__main__': #Per evitar que executi de forma infinita el codi quan es fan forks del procés pare.
    main()