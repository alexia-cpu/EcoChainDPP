from pathlib import Path
from ultralytics import YOLO


def main():
    model = YOLO("./YOLOmodels/yolo26n-cls_v1.0_int8.tflite")

    # Definim la ruta absoluta del projecte
    base_dir = Path(__file__).resolve().parent

    metrics = model.val(
        data="./dataset_EcoChainDPP",
        split="test",
        batch=128,
        imgsz=224,
        workers=2,
        project=str(base_dir / "val" / "yolo26"),
        name="26_V1.0_int8",
        exist_ok=False,
    )

    print(f"Top-1 Accuracy a Test: {metrics.top1:.4f}")
    print(f"Top-5 Accuracy a Test: {metrics.top5:.4f}")


if __name__ == "__main__":
    main()