from ultralytics import YOLO

def main():
    model = YOLO("./YOLOmodels/yolo26n-cls_v1.1.pt")

    source = "./dataset_EcoChainDPP/test/cardboard/1_cardboard.jpg"

    conf = 0.80

    show = True


    results = model(source, conf=conf, show=show)

    for result in results:
        top1 = result.probs.top1  # ID de la clase predicha con mayor puntuación
        top1_conf = result.probs.top1conf  # confianza de la predicción con mayor puntuación
        top1_name = result.names[top1]  # nombre de la clase predicha con mayor puntuación

if __name__ == '__main__': #Per evitar que executi de forma infinita el codi quan es fan forks del procés pare.
    main()