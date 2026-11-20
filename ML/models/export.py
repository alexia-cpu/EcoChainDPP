from ultralytics import YOLO

model = YOLO("./YOLOmodels/yolo26s-cls_v1.5.pt")

data="./dataset_EcoChainDPP"

model.export(format="onnx", data=data, quantize=16)