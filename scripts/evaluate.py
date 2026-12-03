#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    import torch

    if not torch.cuda.is_available():
        raise SystemExit("CUDA khong san sang. Huy evaluate; khong fallback CPU.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, default=ROOT / "models/vape_best.pt")
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    from ultralytics import YOLO

    metrics = YOLO(str(args.weights)).val(
        data=str(ROOT / "data/processed/dataset.yaml"),
        split="test",
        device=0,
        imgsz=args.imgsz,
        batch=16,
        plots=True,
        project=str(ROOT / "runs/vapeguard"),
        name="evaluation",
        exist_ok=True,
    )
    names = metrics.names
    per_class = [
        {
            "id": class_id,
            "name": names[class_id],
            "precision": float(metrics.box.p[class_id]),
            "recall": float(metrics.box.r[class_id]),
            "map50": float(metrics.box.ap50[class_id]),
            "map50_95": float(metrics.box.maps[class_id]),
        }
        for class_id in range(len(metrics.box.maps))
    ]
    report = {
        "map50_95": float(metrics.box.map),
        "map50": float(metrics.box.map50),
        "map75": float(metrics.box.map75),
        "per_class": per_class,
    }
    output = ROOT / "runs/vapeguard/evaluation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

