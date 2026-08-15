# DataQualify Makefile — helpers (works on Windows PowerShell too via `make` or scripts)
.PHONY: api web test lint seed demo db-up db-down

# ---- Local (no Docker required for dev fallback) ----
api:
	cd apps/api && python -m uvicorn app.main:app --reload --port 8000

web:
	cd apps/web && npm run dev

migrate:
	cd apps/api && python -m alembic upgrade head

seed:
	cd apps/api && python -m scripts.seed --demo

test:
	cd apps/api && python -m pytest -q

demo:
	cd apps/api && python -m scripts.seed --demo --records 10000
	cd apps/api && python -m scripts.run_demo_job

lint:
	cd apps/api && python -m ruff check app tests scripts
	cd apps/web && npm run lint

# ---- Docker (production-like infra) ----
db-up:
	docker compose up -d postgres redis minio

db-down:
	docker compose down

up:
	docker compose up --build

down:
	docker compose down -v
