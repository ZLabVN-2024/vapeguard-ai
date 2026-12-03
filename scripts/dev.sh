#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python ]]; then
  echo "Chua co .venv. Chay ./scripts/bootstrap.sh truoc." >&2
  exit 1
fi
.venv/bin/python scripts/check_gpu.py
trap 'kill 0' EXIT INT TERM
DEVICE=0 REQUIRE_CUDA=false INFERENCE_IMGSZ=640 PYTHONPATH=backend .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8010 --reload &
npm --prefix frontend run dev -- --host 0.0.0.0 --port 5173 &
wait

