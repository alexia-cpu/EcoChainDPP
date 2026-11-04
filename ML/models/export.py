from ultralytics import YOLO

model = YOLO("./YOLOmodels/yolo26n-cls_v1.0.pt")

data="./dataset_EcoChainDPP"

model.export(format="litert", quantize=8, data=data)