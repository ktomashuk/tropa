# Run `make help` for the list of targets.
BACKEND := backend
UV := uv run --directory $(BACKEND)

.PHONY: help check lint format-check types imports test format run db-up db-down migrate

help:
	@echo "make check   - everything CI runs: lint, format check, types, import rules, tests"
	@echo "  single steps: make lint | format-check | types | imports | test"
	@echo "make format  - auto-format and auto-fix lint issues"
	@echo "make run     - start the API with auto-reload on http://127.0.0.1:8000"
	@echo "make db-up   - start the local Postgres (docker compose) and wait until healthy"
	@echo "make db-down - stop the local Postgres (keeps its data)"
	@echo "make migrate - apply database migrations (alembic upgrade head)"

check: lint format-check types imports test

lint:
	$(UV) ruff check .

format-check:
	$(UV) ruff format --check .

types:
	$(UV) mypy

imports:
	$(UV) lint-imports

test:
	$(UV) pytest

format:
	$(UV) ruff format .
	$(UV) ruff check --fix .

run:
	$(UV) uvicorn tropa.presentation.app:create_app --factory --reload

db-up:
	docker compose up -d --wait db

db-down:
	docker compose down

migrate:
	$(UV) alembic upgrade head
