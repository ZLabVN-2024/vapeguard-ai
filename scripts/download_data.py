#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Download licensed public vape datasets")
    parser.add_argument("--config", type=Path, default=ROOT / "config/data_sources.yaml")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    api_key = os.getenv("ROBOFLOW_API_KEY")
    enabled = [source for source in config["sources"] if source.get("enabled", True)]
    if any(source["provider"] == "roboflow" for source in enabled) and not api_key:
        raise SystemExit(
            "Thieu ROBOFLOW_API_KEY. Hay chap nhan license dataset, them key vao .env "
            "va chay: export $(grep -v '^#' .env | xargs)"
        )

    raw_dir = ROOT / "data/raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for source in enabled:
        destination = raw_dir / source["name"]
        if any(destination.rglob("data.yaml")):
            print(f"[skip] {source['name']} da ton tai")
            continue
        if source["provider"] == "roboflow":
            from roboflow import Roboflow

            print(f"[download] {source['name']} ({source['license']})")
            project = Roboflow(api_key=api_key).workspace(source["workspace"]).project(source["project"])
            project.version(source["version"]).download(source["format"], location=str(destination))
        else:
            raise ValueError(f"Provider chua ho tro: {source['provider']}")
    print("Hoan tat. Hay kiem tra license va mau anh truoc khi prepare.")


if __name__ == "__main__":
    main()

