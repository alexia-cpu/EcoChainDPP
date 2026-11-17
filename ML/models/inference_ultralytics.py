from ultralytics import YOLO

model = YOLO("./YOLOmodels/yolo26n-cls_v1.1.pt")
results = model("/home/jordi/Baixades/prova1.jpg")  # run inference