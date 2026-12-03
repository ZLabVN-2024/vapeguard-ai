#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def parse_names(value) -> dict[int, str]:
    if isinstance(value, list):
        return {i: str(name).strip().lower() for i, name in enumerate(value)}
    return {int(i): str(name).strip().lower() for i, name in value.items()}


def group_key(path: Path) -> str:
    stem = path.stem.split(".rf.")[0]
    stem = re.sub(r"(_jpg|_png|_jpeg)$", "", stem, flags=re.IGNORECASE)
    return stem.lower()


def split_for(key: str) -> str:
    value = int(hashlib.sha1(key.encode()).hexdigest()[:8], 16) % 100
    return "train" if value < 80 else "val" if value < 90 else "test"


def find_label(image: Path) -> Path | None:
    candidates = [
        image.parent.parent / "labels" / f"{image.stem}.txt",
        Path(str(image).replace("/images/", "/labels/")).with_suffix(".txt"),
    ]
    return next((candidate for candidate in candidates if candidate.exists()), None)


def main() -> None:
    config = yaml.safe_load((ROOT / "config/data_sources.yaml").read_text(encoding="utf-8"))
    label_map = {str(k).lower(): v for k, v in config["label_map"].items()}
    target_names = {int(k): v for k, v in config["target_names"].items()}
    target_ids = {name: class_id for class_id, name in target_names.items()}
    output = ROOT / "data/processed"
    if output.exists():
        shutil.rmtree(output)
    for split in ("train", "val", "test"):
        (output / split / "images").mkdir(parents=True, exist_ok=True)
        (output / split / "labels").mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    counts: Counter = Counter()
    manifest: list[dict] = []
    yaml_files = list((ROOT / "data/raw").rglob("data.yaml")) + list((ROOT / "data/raw").rglob("dataset.yaml"))
    if not yaml_files:
        raise SystemExit("Chua co dataset. Chay scripts/download_data.py truoc.")

    for yaml_path in yaml_files:
        metadata = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        source_names = parse_names(metadata.get("names", {}))
        source_root = yaml_path.parent
        images = [p for p in source_root.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS and "images" in p.parts]
        for image in images:
            digest = hashlib.sha1(image.read_bytes()).hexdigest()
            if digest in seen_hashes:
                counts["duplicate"] += 1
                continue
            seen_hashes.add(digest)
            label_path = find_label(image)
            output_lines: list[str] = []
            output_seen: set[str] = set()
            if label_path:
                for line in label_path.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if len(parts) < 5:
                        counts["bad_label"] += 1
                        continue
                    source_name = source_names.get(int(float(parts[0])), "")
                    target_name = label_map.get(source_name)
                    if target_name in target_ids:
                        mapped = " ".join([str(target_ids[target_name]), *parts[1:5]])
                        if mapped in output_seen:
                            counts["duplicate_label"] += 1
                            continue
                        output_seen.add(mapped)
                        output_lines.append(mapped)
                        counts[target_name] += 1
            split = split_for(group_key(image))
            unique_name = f"{yaml_path.parent.name}_{digest[:10]}{image.suffix.lower()}"
            destination = output / split / "images" / unique_name
            shutil.copy2(image, destination)
            (output / split / "labels" / f"{Path(unique_name).stem}.txt").write_text(
                "\n".join(output_lines) + ("\n" if output_lines else ""), encoding="utf-8"
            )
            counts[f"images_{split}"] += 1
            counts["negative"] += int(not output_lines)
            manifest.append({"image": str(destination.relative_to(ROOT)), "source": str(yaml_path.relative_to(ROOT)), "split": split, "group": group_key(image), "sha1": digest})

    dataset_yaml = {
        "path": str(output.resolve()),
        "train": "train/images",
        "val": "val/images",
        "test": "test/images",
        "names": target_names,
    }
    (output / "dataset.yaml").write_text(yaml.safe_dump(dataset_yaml, sort_keys=False), encoding="utf-8")
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(counts, ensure_ascii=False, indent=2))
    print(f"Dataset: {output / 'dataset.yaml'}")


if __name__ == "__main__":
    main()

