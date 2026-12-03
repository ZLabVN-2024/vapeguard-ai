#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import cv2


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract diverse frames from local training clips")
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/videos")
    parser.add_argument("--output", type=Path, default=ROOT / "data/raw/local_unlabeled/images")
    parser.add_argument("--every-seconds", type=float, default=1.0)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    videos = [p for p in args.input.rglob("*") if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}]
    if not videos:
        raise SystemExit(f"Khong tim thay video trong {args.input}")
    total = 0
    for video in videos:
        capture = cv2.VideoCapture(str(video))
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        stride = max(1, round(fps * args.every_seconds))
        index = 0
        saved = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % stride == 0:
                output = args.output / f"{video.stem}_{index:08d}.jpg"
                cv2.imwrite(str(output), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                saved += 1
                total += 1
            index += 1
        capture.release()
        print(f"{video.name}: {saved} frames")
    print(f"Tong: {total} frames. Gan nhan vape/smoke bang CVAT hoac Label Studio truoc khi prepare.")


if __name__ == "__main__":
    main()

