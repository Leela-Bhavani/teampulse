# TeamPulse developer shortcuts
.PHONY: help install db-up db-down migrate seed backend frontend test test-backend test-frontend lint build docker-up docker-down

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: ## install backend + frontend dependencies
	cd backend && python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
	cd frontend && npm install

db-up: ## start PostgreSQL with docker compose
	docker compose up -d db

db-down: ## stop PostgreSQL
	docker compose down

migrate: ## apply database migrations
	cd backend && ./.venv/bin/alembic upgrade head

seed: ## load demo data (drops existing demo data)
	cd backend && ./.venv/bin/python -m app.seed.seed --force

backend: ## run the API on :8000
	cd backend && ./.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend: ## run the Vite dev server on :5173
	cd frontend && npm run dev

test: test-backend test-frontend ## run every automated test

test-backend: ## run pytest
	cd backend && ./.venv/bin/pytest

test-frontend: ## run vitest
	cd frontend && npm test

build: ## production build of the frontend
	cd frontend && npm run build

docker-up: ## build and start the whole stack
	docker compose up --build -d

docker-down: ## stop the stack
	docker compose down
