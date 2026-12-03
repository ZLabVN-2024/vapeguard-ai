#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip wheel
.venv/bin/pip install -r backend/requirements.txt
npm --prefix frontend install
.venv/bin/python scripts/check_gpu.py
echo "VapeGuard AI da san sang. Chay: make dev"

