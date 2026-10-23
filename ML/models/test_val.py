from ultralytics import YOLO

def main():
    model = YOLO("./YOLOmodels/yolo26n-cls_v1.0.pt")

    metrics = model.val( data="./dataset_EcoChainDPP",split="test", batch=128,imgsz=224,workers=2,project="./val/yolo26",name="26_V1.0_run", exist_ok=False)
    print(f"Top-1 Accuracy a Test: {metrics.top1:.4f}")
    print(f"Top-5 Accuracy a Test: {metrics.top5:.4f}")

if __name__ == '__main__':
    main()