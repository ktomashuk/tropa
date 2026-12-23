# Run `make help` for the list of targets.
BACKEND := backend
UV := uv run --directory $(BACKEND)
NPM := npm --prefix frontend

.PHONY: help check lint format-check types imports test lint-web types-web test-web format run web \
	dev db-up db-down migrate

help:
	@echo "make check   - everything CI runs: lint, format check, types, import rules, tests,"
	@echo "               frontend lint, types and tests"
	@echo "  single steps: make lint | format-check | types | imports | test | lint-web | types-web |"
	@echo "               test-web"
	@echo "make format  - auto-format and auto-fix lint issues (backend and frontend)"
	@echo "make run     - start the API with auto-reload and dev login on http://127.0.0.1:8000"
	@echo "make web     - start the frontend dev server on http://127.0.0.1:5173"
	@echo "make dev     - start both (API + frontend); Ctrl-C stops both"
	@echo "make db-up   - start the local Postgres (docker compose) and wait until healthy"
	@echo "make db-down - stop the local Postgres (keeps its data)"
	@echo "make migrate - apply database migrations (alembic upgrade head)"

check: lint format-check types imports test lint-web types-web test-web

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

lint-web:
	$(NPM) run lint

types-web:
	$(NPM) run typecheck

test-web:
	$(NPM) test

format:
	$(UV) ruff format .
	$(UV) ruff check --fix .
	$(NPM) run lint:fix

# Dev login (POST /auth/dev) is on for local runs; it is off by default and refused in prod.
run:
	TROPA_DEV_LOGIN=1 $(UV) uvicorn tropa.presentation.app:create_app --factory --reload

# Runs vite directly instead of `npm run dev`: npm's `sh -c vite` does not
# pass a TERM on, so vite would be left running. `exec` makes vite make's own
# child. Keep this in step with the `dev` script in frontend/package.json.
web:
	cd frontend && exec ./node_modules/.bin/vite

# Starts both servers in the background of one shell and waits. Ctrl-C
# reaches every process in the foreground group, so both servers stop. On
# INT/TERM/exit the trap also TERMs the two sub-makes, never make's caller.
# Known gap: if one server exits, the other keeps running.
dev:
	$(MAKE) run & a=$$!; $(MAKE) web & b=$$!; \
	trap 'kill $$a $$b 2>/dev/null' INT TERM EXIT; wait

db-up:
	docker compose up -d --wait db

db-down:
	docker compose down

migrate:
	$(UV) alembic upgrade head
