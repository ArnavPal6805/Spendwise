.PHONY: up down reset logs dev-api dev-web test e2e lint migrate seed

up:            ## Build and start the full stack (http://localhost:8080)
	docker compose up -d --build
down:          ## Stop the stack (keeps data)
	docker compose down
reset:         ## Stop the stack and delete all data
	docker compose down -v
logs:
	docker compose logs -f backend

dev-api:       ## Run the API locally with reload (needs PostgreSQL; see backend/.env.example)
	cd backend && .venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --reload --port 8000
dev-web:       ## Run the Vite dev server (proxies /api to :8000)
	cd frontend && npm run dev

test:          ## Run backend and frontend tests
	cd backend && .venv/bin/pytest
	cd frontend && npm test
e2e:           ## Browser tests against the running stack (run `make up` first)
	cd frontend && npm run e2e
lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd frontend && npm run typecheck
migrate:       ## Create a migration after changing models: make migrate m="add x"
	cd backend && .venv/bin/alembic revision --autogenerate -m "$(m)"
seed:          ## (Re)create the demo account
	cd backend && .venv/bin/python -m app.seed --reset
