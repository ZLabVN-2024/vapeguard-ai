#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.vision.engine import VisionEngine  # noqa: E402


def main() -> None:
    settings = get_settings()
    engine = VisionEngine(settings)
    frame = np.zeros((640, 960, 3), dtype=np.uint8)
    annotated, decisions = engine.process(frame, threshold=0.72)
    assert annotated.shape == frame.shape
    print(f"Vision GPU smoke test: OK | decisions={len(decisions)} | zero_shot={engine.zero_shot}")


if __name__ == "__main__":
    main()

