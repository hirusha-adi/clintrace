.PHONY: install infra-up infra-down migrate backend frontend dev demo test test-unit test-integration lint format typecheck ingest-wikimed evaluate doctor seed-fixtures

UV ?= uv
COMPOSE ?= docker compose
PYTHON ?= $(UV) run
BACKEND_DIR := backend
FRONTEND_DIR := frontend

install:
	cd $(BACKEND_DIR) && $(UV) sync --all-extras
	cd $(FRONTEND_DIR) && npm install
	cp -n .env.example .env || true

infra-up:
	$(COMPOSE) up -d postgres opensearch
	@echo "Waiting for services..."
	@sleep 5
	@$(COMPOSE) ps

infra-down:
	$(COMPOSE) down

migrate:
	cd $(BACKEND_DIR) && $(PYTHON) alembic upgrade head

backend:
	cd $(BACKEND_DIR) && $(PYTHON) uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

frontend:
	cd $(FRONTEND_DIR) && npm run dev -- --host 127.0.0.1 --port 5173

dev:
	@echo "Start infra with: make infra-up"
	@echo "Then run backend and frontend in separate terminals:"
	@echo "  make backend"
	@echo "  make frontend"

seed-fixtures:
	cd $(BACKEND_DIR) && $(PYTHON) medrag seed fixtures

demo: infra-up migrate seed-fixtures
	@echo ""
	@echo "Demo data loaded."
	@echo "Start the API:   make backend"
	@echo "Start the UI:    make frontend"
	@echo "Open:            http://127.0.0.1:5173"
	@echo "API health:      http://127.0.0.1:8000/api/v1/health"
	@echo "Sample retrieve:"
	@echo '  curl -s -X POST http://127.0.0.1:8000/api/v1/retrieve -H "Content-Type: application/json" -d "{\"query\":\"first-line treatment for hypertension\",\"jurisdiction\":\"AU\"}" | head -c 2000'
	@echo ""

test:
	cd $(BACKEND_DIR) && $(PYTHON) pytest -q
	cd $(FRONTEND_DIR) && npm run typecheck

test-unit:
	cd $(BACKEND_DIR) && $(PYTHON) pytest -q tests/unit

test-integration:
	cd $(BACKEND_DIR) && $(PYTHON) pytest -q tests/integration

lint:
	cd $(BACKEND_DIR) && $(PYTHON) ruff check app tests
	cd $(FRONTEND_DIR) && npm run lint

format:
	cd $(BACKEND_DIR) && $(PYTHON) ruff format app tests
	cd $(FRONTEND_DIR) && npm run format

typecheck:
	cd $(BACKEND_DIR) && $(PYTHON) pyright
	cd $(FRONTEND_DIR) && npm run typecheck

ingest-wikimed:
	@test -n "$(ZIM)" || (echo "Usage: make ingest-wikimed ZIM=/absolute/path/to/file.zim" && exit 1)
	cd $(BACKEND_DIR) && $(PYTHON) medrag ingest wikimed --zim "$(ZIM)"

evaluate:
	cd $(BACKEND_DIR) && $(PYTHON) medrag evaluate

doctor:
	cd $(BACKEND_DIR) && $(PYTHON) medrag doctor
