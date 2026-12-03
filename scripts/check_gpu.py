#!/usr/bin/env python3
from __future__ import annotations

import sys


def main() -> None:
    try:
        import torch
    except ImportError as exc:
        raise SystemExit("PyTorch chua duoc cai trong moi truong nay") from exc
    if not torch.cuda.is_available():
        raise SystemExit("CUDA khong san sang. Dung train de tranh roi ve CPU.")
    props = torch.cuda.get_device_properties(0)
    print(f"PyTorch: {torch.__version__}")
    print(f"CUDA runtime: {torch.version.cuda}")
    print(f"GPU: {props.name}")
    print(f"VRAM: {props.total_memory / 1024**3:.1f} GB")
    print(f"Compute capability: {props.major}.{props.minor}")
    tensor = torch.randn(512, 512, device="cuda")
    result = tensor @ tensor
    torch.cuda.synchronize()
    print(f"CUDA smoke test: OK ({result.device})")


if __name__ == "__main__":
    main()

