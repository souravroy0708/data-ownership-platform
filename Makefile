.DEFAULT_GOAL := help
SHELL := /bin/bash

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n",$$1,$$2}'

secrets: ## Fill JWT_SECRET and MASTER_KEY_B64 in .env (creates .env from the example)
	@test -f .env || cp .env.example .env
	@python3 scripts/make_secrets.py .env

up: ## Build and start everything with Docker (http://localhost:8080)
	docker compose up -d --build
	@echo "Website: http://localhost:8080   API docs: http://localhost:8000/api/docs"

up-ai: ## Same as up, plus the LiteLLM gateway (set AI_PROVIDER=litellm and an API key)
	docker compose --profile ai up -d --build

seed: ## Load demo data (password Demo12345!)
	docker compose --profile demo run --rm seed

down: ## Stop containers (data kept)
	docker compose down

reset: ## Stop and delete ALL data volumes
	docker compose down -v

logs: ## Follow API logs
	docker compose logs -f api

# ---- Local development without Docker for the app (Postgres still needed) ----
dev-db: ## Start only Postgres + MinIO in Docker for local development
	docker compose up -d db minio

install: ## Install backend and frontend dependencies locally
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
	cd frontend && npm install

migrate: ## Run DB migrations locally
	cd backend && .venv/bin/alembic upgrade head

dev-api: ## Run the API locally with reload on :8000
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web: ## Run the website locally with hot reload on :5173
	cd frontend && npm run dev

test: ## Run backend tests (needs Postgres; creates dop_test)
	cd backend && .venv/bin/pytest -q

lint: ## Lint and type-check
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd frontend && npm run typecheck
