#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import yaml
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def main() -> None:
    dataset = ROOT / "data/processed/dataset.yaml"
    if not dataset.exists():
        raise SystemExit("Chua co data/processed/dataset.yaml")
    config = yaml.safe_load(dataset.read_text(encoding="utf-8"))
    names = {int(k): v for k, v in config["names"].items()}
    report: dict = {}
    errors: list[str] = []
    for split in ("train", "val", "test"):
        image_dir = Path(config["path"]) / split / "images"
        label_dir = Path(config["path"]) / split / "labels"
        counter: Counter = Counter()
        for image in (path for path in image_dir.iterdir() if path.suffix.lower() in IMAGE_EXTENSIONS):
            try:
                width, height = Image.open(image).size
                if min(width, height) < 160:
                    counter["tiny_image"] += 1
            except Exception as exc:
                errors.append(f"{image}: {exc}")
                continue
            label = label_dir / f"{image.stem}.txt"
            if not label.exists():
                errors.append(f"Thieu label: {label}")
                continue
            lines = label.read_text(encoding="utf-8").splitlines()
            if len(lines) != len(set(lines)):
                errors.append(f"Label trung lap: {label}")
            counter["images"] += 1
            counter["negative_images"] += int(not lines)
            for line in lines:
                values = line.split()
                if len(values) != 5:
                    errors.append(f"Label sai cot: {label}: {line}")
                    continue
                class_id = int(values[0])
                box = [float(v) for v in values[1:]]
                if class_id not in names or any(v < 0 or v > 1 for v in box) or box[2] <= 0 or box[3] <= 0:
                    errors.append(f"Label khong hop le: {label}: {line}")
                else:
                    counter[f"boxes_{names[class_id]}"] += 1
        report[split] = dict(counter)
    report["errors"] = errors[:100]
    output = ROOT / "data/processed/audit.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(f"Audit that bai voi {len(errors)} loi")


if __name__ == "__main__":
    main()

