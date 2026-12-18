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
dev-db: ## Start only Postgres in Docker for local development
	docker compose up -d db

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

test-llm: ## Guardrail attacks against REAL Claude (needs ANTHROPIC_API_KEY in .env; costs a few cents)
	@set -a; . ./.env; set +a; cd backend && LIVE_LLM=1 LIVE_PROVIDER=anthropic .venv/bin/pytest -q tests/live -s

test-llm-litellm: ## Same attacks through the LiteLLM gateway (run make up-ai first)
	@set -a; . ./.env; set +a; cd backend && LIVE_LLM=1 LIVE_PROVIDER=litellm LITELLM_BASE_URL=http://localhost:4000 \
		LITELLM_API_KEY=$$LITELLM_MASTER_KEY .venv/bin/pytest -q tests/live -s

inspect-at-rest: ## Acceptance 5 by hand: show what the DB and file storage hold (add words to search: W="61,250")
	docker compose exec api python -m scripts.inspect_at_rest $(W)

lint: ## Lint and type-check
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd frontend && npm run typecheck
