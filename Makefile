.PHONY: dev api web test train data audit docker docker-gpu docker-down

dev:
	./scripts/dev.sh

api:
	.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload

web:
	npm --prefix frontend run dev -- --host 0.0.0.0

test:
	.venv/bin/python -m pytest -q
	npm --prefix frontend run build

data:
	.venv/bin/python scripts/download_data.py
	.venv/bin/python scripts/prepare_dataset.py

audit:
	.venv/bin/python scripts/audit_dataset.py

train:
	.venv/bin/python scripts/train.py --epochs 30 --batch 16 --imgsz 640

docker:
	docker compose up --build -d vapeguard

docker-gpu:
	docker compose --profile gpu up --build -d vapeguard-gpu

docker-down:
	docker compose down

