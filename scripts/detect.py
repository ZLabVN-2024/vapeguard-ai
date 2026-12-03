#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    import torch

    parser = argparse.ArgumentParser(description="Detect vape/smoke in an image or video using CUDA only")
    parser.add_argument("source", help="Image, video, USB index, or RTSP URL")
    parser.add_argument("--weights", type=Path, default=ROOT / "models/vape_best.pt")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA khong san sang. Huy detect; khong fallback CPU.")

    from ultralytics import YOLO

    results = YOLO(str(args.weights)).predict(
        source=args.source,
        device=0,
        imgsz=args.imgsz,
        conf=args.conf,
        quantize=16,
        save=True,
        project=str(ROOT / "runs/vapeguard"),
        name="detect",
        exist_ok=True,
        verbose=False,
    )
    detections = []
    for result in results:
        if result.boxes is None:
            continue
        for class_id, confidence, box in zip(
            result.boxes.cls.tolist(), result.boxes.conf.tolist(), result.boxes.xyxy.tolist(), strict=False
        ):
            detections.append(
                {
                    "source": str(result.path),
                    "class": result.names[int(class_id)],
                    "confidence": round(float(confidence), 4),
                    "xyxy": [round(float(value), 1) for value in box],
                }
            )
    print(json.dumps(detections, ensure_ascii=False, indent=2))
    print(f"Output: {ROOT / 'runs/vapeguard/detect'}")


if __name__ == "__main__":
    main()
