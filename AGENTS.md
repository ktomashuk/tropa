# AGENTS.md

The guide for any coding agent (and human) working on Tropa. Read it fully
before touching code. Tool-specific files (e.g. `CLAUDE.md`) only add to it.

## What this is

Tropa is a cooperative idle game: a FastAPI + PostgreSQL backend and a
Vite + TypeScript client that runs as a Telegram Mini App.

- Product design: `docs/specs/2026-12-04-tropa-mvp-design.md`
- How work flows (tickets, branches, PRs, review): `docs/workflow.md`
- Code structure and layer rules: `docs/architecture.md`
- Code style and testing rules: `docs/conventions.md`

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for
you), Node 26 with npm (the frontend), `make`, `jq` (used by the Claude Code
format hook in `.claude/`), and Docker with Compose (local Postgres and the
DB-backed tests).

```sh
cd backend && uv sync                # creates backend/.venv with all dependencies
uv run pre-commit install            # once per clone: ruff, eslint, tsc + hygiene checks on every commit
cd ../frontend && npm ci             # creates frontend/node_modules from package-lock.json
```

Python 3.12 is pinned in `backend/.python-version`; uv downloads it if needed.
If you delete and recreate `backend/.venv`, run `uv run pre-commit install` again.

Pre-commit runs the fast checks; CI runs `make check` on every PR and push to
`main`, and the `ci` check must be green before a PR can merge.

### Database

```sh
make db-up     # Postgres 16 from docker-compose.yml on localhost:5432, waits until healthy
make db-down   # stop it; the data volume is kept
make migrate   # alembic upgrade head
```

Configuration comes from `TROPA_*` environment variables
(`tropa.infrastructure.settings`). The defaults match `docker-compose.yml`, so
no `.env` is needed locally; to override, copy `backend/.env.example` to
`backend/.env` (gitignored). `TROPA_ENV` (`dev` | `test` | `prod`, default
`dev`) selects the environment; in `prod` there is no default database URL, so
startup fails unless `TROPA_DATABASE_URL` is set. `TROPA_DEV_LOGIN` (default
off) enables `POST /auth/dev`, signing in as anyone by name; `make run` and
`make dev` turn it on, and startup fails if it is on in `prod`.
`TROPA_TELEGRAM_BOT_TOKEN` signs Telegram Mini App init data for
`POST /auth/telegram`; when it is blank that route answers 503, and in `prod`
startup fails without it. New migration:
`cd backend && uv run alembic revision -m "<what>"`.

**Docker must be running for `make check`.** The tests start their own
throwaway Postgres with testcontainers (independent of `make db-up`); without
Docker the DB tests fail, they do not skip.

### Frontend

Vite + plain TypeScript in `frontend/`. Node 26 is pinned in
`frontend/.nvmrc` (`nvm use` picks it up). In development the page calls
`/api/...` on the Vite dev server, which proxies to the API on port 8000 with
the `/api` prefix removed (`frontend/vite.config.ts`), so no CORS is needed.

## Run

```sh
make run   # API with auto-reload on http://127.0.0.1:8000 (try /health, /docs)
make web   # frontend dev server on http://127.0.0.1:5173 (needs the API for live data)
make dev   # both at once; Ctrl-C stops both
```

The page at http://127.0.0.1:5173 shows the API and database status from
`/health`.

## Test and check

```sh
make check    # everything CI runs: ruff lint, ruff format check, mypy, import rules, pytest,
              # frontend eslint, tsc and Vitest
make format   # auto-format and auto-fix lint issues (ruff, eslint --fix)
make test     # just the backend tests (or: cd backend && uv run pytest path/to/test.py)
make test-web # just the frontend tests (or: cd frontend && npx vitest run src/auth.test.ts)
```

`make check` must pass before you call work done.

## Working on a ticket

Every change belongs to a Jira ticket in project `TROP`
(site `kirilltomashchuk.atlassian.net`). The full procedure is in
`docs/workflow.md`; the short version:

| What | Rule |
|---|---|
| Branch | `TROP-<n>-<short-slug>`, from up-to-date `main` |
| Commit | `TROP-<n>: <imperative summary>`; commit as you go, small and focused |
| PR title | `TROP-<n>: <summary>` |
| PR body | `.github/pull_request_template.md`, every section filled |
| Scope | Only what the ticket asks. Anything else becomes a new ticket. |
| Size | Reviewable in one sitting: about 400 changed lines max, excluding lockfiles and generated migrations |

## Hard rules for agents

- **Never approve, merge, push to `main`, or force-push.** Fix mistakes with
  new commits. Humans review and merge.
- Never commit secrets, tokens or `.claude/settings.local.json`.
- Never change files outside the ticket's scope "while you're there".
- Run all checks before saying work is done, and report failures honestly.
- When the ticket is ambiguous, stop and ask; don't guess.
