#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")


def require_gpu() -> None:
    import torch

    if not torch.cuda.is_available():
        raise SystemExit("CUDA khong san sang. Huy train; khong fallback CPU.")
    props = torch.cuda.get_device_properties(0)
    print(f"GPU: {props.name} | VRAM {props.total_memory / 1024**3:.1f} GB | CUDA {torch.version.cuda}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train VapeGuard detector on NVIDIA GPU only")
    parser.add_argument("--model", default="yolo11s.pt")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch", type=int, default=16, help="RTX 5050 8 GB: batch 16 tai imgsz 640")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    require_gpu()
    dataset = ROOT / "data/processed/dataset.yaml"
    if not dataset.exists():
        raise SystemExit("Thieu data/processed/dataset.yaml. Chay download + prepare + audit truoc.")

    from ultralytics import YOLO

    checkpoint = ROOT / "runs/vapeguard/train/weights/last.pt"
    if args.resume:
        if not checkpoint.exists():
            raise SystemExit(f"Khong tim thay checkpoint de resume: {checkpoint}")
        model = YOLO(str(checkpoint))
    else:
        model = YOLO(args.model)
    results = model.train(
        data=str(dataset),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=0,
        workers=8,
        amp=True,
        cache="disk",
        optimizer="auto",
        patience=10,
        close_mosaic=10,
        cos_lr=True,
        project=str(ROOT / "runs/vapeguard"),
        name="train",
        exist_ok=True,
        pretrained=True,
        seed=42,
        deterministic=True,
        resume=args.resume,
        plots=True,
    )
    best = Path(results.save_dir) / "weights/best.pt"
    destination = ROOT / "models/vape_best.pt"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, destination)
    print(f"Best model: {destination}")


if __name__ == "__main__":
    main()

