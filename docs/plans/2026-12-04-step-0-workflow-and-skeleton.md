# Step 0 — Workflow & Walking Skeleton

Date: 2026-12-04
Status: approved (2026-12-04)
Epic: Step 0 — Workflow & walking skeleton (Jira: TROP-1)

Specs:
- `docs/specs/2026-12-04-dev-workflow-design.md` (workflow, §5.0 bootstrapping)
- `docs/specs/2026-12-04-tropa-mvp-design.md` (product; milestone 0 = walking skeleton)

**Outcome:** a repo where any contributor's agent knows the rules, every PR is
gated by CI and owner approval, `/work-ticket TROP-n` runs the ticket loop, and
a FastAPI + Postgres + Vite skeleton proves the stack end to end.

**Order and dependencies.** Tickets are done strictly in order. 1–5 are
driven by hand in the main session (workflow §5.0) — that includes 6 and 7,
which build the skills. From ticket 8 on, tickets go through `/work-ticket`,
so the skills are tested on real code before Milestone 1.

```
1 specs+plan → 2 repo standards → 3 backend skeleton → 4 CI & gates
  → 5 Claude layer → 6 /work-ticket → 7 /address-review
  → 8 Postgres+Alembic → 9 frontend skeleton → 10 /plan-to-jira
```

Every ticket type below is **Task** (technical work). Plan ticket *n* = Jira `TROP-(n+1)`; the epic is `TROP-1`.

---

## 1. Add design specs and Step 0 plan

Jira: TROP-2 · Depends on: —

**Goal:** get the approved specs and this plan into `main` as the project's
first reviewed PR, and dry-run the PR flow.

**Scope**
- `docs/specs/2026-12-04-tropa-mvp-design.md`, `docs/specs/2026-12-04-dev-workflow-design.md`.
- This plan, with Jira keys written back after tickets are created.

**Out of scope:** any code or tooling.

**Acceptance criteria**
- PR authored by `ktomashuk-bot`, approved and squash-merged by `ktomashuk`.
- The plan in `main` has a Jira key for the epic and every ticket.

---

## 2. Repository standards and agent guide

Jira: TROP-3 · Depends on: TROP-2

**Goal:** any contributor's agent can learn the rules from the repo alone.

**Scope**
- `.gitignore`: Python, Node, `.env*`, `.claude/settings.local.json`, IDE files.
- `AGENTS.md`: setup/run/test (placeholder sections filled by later tickets),
  branch/commit/PR rules, "agents never approve, merge or push to `main`",
  links to the docs below.
- `CLAUDE.md`: `@AGENTS.md` plus "for ticket work the repo's process and
  skills take precedence over general-purpose plugins".
- `docs/workflow.md`: the full lifecycle in plain terms (statuses, ticket
  template, branch `TROP-n-slug`, commit `TROP-n: …`, PR title and body, review
  rounds, who approves, Done) — enough to follow by hand with any tool.
- `docs/architecture.md`, `docs/conventions.md`: short stubs (headings + what
  will go there).
- `.github/pull_request_template.md` (body sections from workflow §5.4).
- `.github/CODEOWNERS`: `* @ktomashuk`.

**Out of scope:** code, CI, `.claude/` files.

**Acceptance criteria**
- A reader who only has `AGENTS.md` + `docs/workflow.md` can name the branch,
  commit, PR title and status transitions for a ticket.
- `.claude/settings.local.json` is ignored via `.gitignore`.
- **Human step (owner, after merge):** in the `main` ruleset enable "require
  code owner review", "require approval of the most recent push", and allow
  squash merges only.

---

## 3. Backend skeleton with health endpoint

Jira: TROP-4 · Depends on: TROP-3

**Goal:** a runnable, tested FastAPI app in the agreed clean-architecture
layout, with the quality tools wired in.

**Scope**
- `backend/` uv project (Python 3.12): `pyproject.toml`, `uv.lock`.
- `backend/src/tropa/{domain,application,infrastructure,api}/` packages;
  `api/app.py` with `create_app() -> FastAPI`; `GET /health` → `200 {"status": "ok"}`.
- Tools configured in `pyproject.toml`: ruff (lint + format), mypy (strict on
  `domain`, `application`), import-linter contract for the dependency rule
  (`api → application → domain`; `domain` imports neither FastAPI nor
  SQLAlchemy), pytest.
- Root `Makefile` with `make check` (lint, format check, types, import rules,
  tests) and `make run`.
- `tests/api/test_health.py` (httpx/TestClient).
- Fill `docs/architecture.md` (layers, dependency rule, where code goes) and
  the Python part of `docs/conventions.md`; fill setup/run/test in `AGENTS.md`.

**Out of scope:** database, settings beyond what `/health` needs, frontend.

**Acceptance criteria**
- `make check` passes on a clean clone after `uv sync`.
- An import from `tropa.domain` into FastAPI/SQLAlchemy, or from `domain` into
  `api`, makes `make check` fail (verified once, by hand, in the PR notes).
- `GET /health` returns `{"status": "ok"}` under test and via `make run`.

---

## 4. CI and pre-commit quality gates

Jira: TROP-5 · Depends on: TROP-4

**Goal:** no PR can merge unless the same checks as `make check` pass.

**Scope**
- `.github/workflows/ci.yml`: job named **`ci`**, on pull requests and pushes
  to `main`; installs uv + Python 3.12, runs `make check`; caches uv.
- `.pre-commit-config.yaml`: ruff (lint + format) and basic hygiene hooks;
  `AGENTS.md` explains `pre-commit install`.

**Out of scope:** Postgres in CI (ticket 8), frontend checks (ticket 9).

**Acceptance criteria**
- The PR for this ticket shows a green `ci` check.
- A deliberately failing commit on a throwaway branch shows a red `ci`
  (documented in the PR, branch deleted).
- **Human step (owner, after merge):** add `ci` as a required status check on
  the `main` ruleset.

---

## 5. Claude Code project settings and agents

Jira: TROP-6 · Depends on: TROP-5

**Goal:** Claude Code sessions in this repo share permissions, guardrails and
the two worker agents.

**Scope**
- `.claude/settings.json`:
  - allow: `make *`, `uv run *`, `git` read/branch/commit/push commands,
    `gh pr view|list|create|diff`, `gh pr comment`.
  - deny: `gh pr merge*`, `gh pr review*--approve*`, `git push*main*`,
    `git push --force*`, merging via `gh api`.
  - PostToolUse hook on Write|Edit: ruff format + fix for edited `*.py`
    files under `backend/`.
  - `"attribution": {"sessionUrl": false}`: keep the `Co-Authored-By` trailer
    and the "Generated with Claude Code" PR line, but no session links (the
    repo is public and the links are private to their owner).
- `.claude/agents/implementer.md`: implements one ticket test-first within
  its scope; reads `AGENTS.md` and `docs/`; runs `make check` before
  reporting; never pushes or touches Jira; reports changes and doubts.
- `.claude/agents/reviewer.md`: fresh-context review of `git diff main...HEAD`
  against the ticket's acceptance criteria and `docs/`; ranked findings
  (severity, file:line, why); changes nothing.

**Out of scope:** skills (tickets 6, 7, 10).

**Acceptance criteria**
- In a Claude session, `gh pr merge` and `git push origin main` are refused by
  settings (shown in PR notes).
- Editing a badly formatted `.py` file is auto-formatted by the hook.
- Both agents are listed by Claude Code and run on a sample prompt.

---

## 6. `/work-ticket` skill

Jira: TROP-7 · Depends on: TROP-6

**Goal:** one command runs the per-ticket loop from workflow §5.4.

**Scope**
- `.claude/skills/work-ticket/SKILL.md`, invoked as `/work-ticket TROP-n`:
  1. read ticket via Atlassian MCP; check dependencies are Done (move merged
     ones to Done); confirm with the human; transition to In Progress;
  2. branch `TROP-n-slug` from fresh `origin/main`;
  3. dispatch implementer; 4. dispatch reviewer, ≤ 2 fix rounds;
  5. `make check`; 6. push, open PR from the template, Jira comment
     `[agent] PR: <url>`, transition to In Review; 7. stop.
- Mentions `docs/workflow.md` as the source of truth.

**Out of scope:** handling review comments (ticket 7).

**Acceptance criteria**
- Dry run from this branch against ticket 7: steps 1–2 (read ticket, check
  dependencies, propose branch name) work, with transitions skipped; output
  shown in the PR notes.
- Real validation happens on tickets 8–9; problems found there become Bug
  tickets, not silent fixes.

---

## 7. `/address-review` skill

Jira: TROP-8 · Depends on: TROP-7

**Goal:** the agent addresses the owner's PR comments without losing any.

**Scope**
- `.claude/skills/address-review/SKILL.md`, invoked as `/address-review TROP-n`:
  find the PR by branch; read unresolved review comments (`gh api`); fix each
  via implementer on the same branch; `make check`; push; reply to each
  comment with what changed (or why not); transition ticket to In Review.

**Out of scope:** resolving threads (the owner resolves).

**Acceptance criteria**
- Dogfooded on this ticket's own PR: the owner leaves at least one review
  comment, `/address-review` (run from this branch) fixes it and replies.
- Used again on tickets 8–9 reviews.

---

## 8. Postgres, settings and Alembic

Jira: TROP-9 · Depends on: TROP-8 · Run via `/work-ticket`

**Goal:** the backend talks to Postgres with migrations and real-DB tests.

**Scope**
- `docker-compose.yml` with Postgres 16 for local dev; `make db-up`.
- `tropa.infrastructure.settings` (pydantic-settings, `TROPA_` prefix,
  `TROPA_DATABASE_URL`); `.env.example`.
- SQLAlchemy 2 async engine + session factory in `infrastructure/db.py`.
- Alembic in `backend/` with an initial empty migration; `make migrate`.
- `/health` adds `"db": "ok" | "error"` (returns 503 when the DB is down).
- pytest fixture providing a Postgres with migrations applied (testcontainers
  or compose — builder's choice per product spec §6); one integration test.
- CI runs the integration tests against Postgres.
- `docs/architecture.md`: persistence section; `AGENTS.md`: DB setup.

**Out of scope:** any domain tables.

**Acceptance criteria**
- `make check` runs the DB-backed test locally and in `ci`.
- `/health` reports `"db": "error"` with 503 when Postgres is stopped (test).

---

## 9. Frontend skeleton

Jira: TROP-10 · Depends on: TROP-9 · Run via `/work-ticket`

**Goal:** a Vite + TypeScript page that proves the client can reach the API.

**Scope**
- `frontend/`: Vite + plain TypeScript, no UI framework; one page that calls
  `/health` and shows API and DB status.
- Vite dev proxy to the backend; `make dev` runs both (or documents two
  commands).
- Checks: `tsc --noEmit` + a linter, added to `make check`, pre-commit and `ci`.
- `docs/conventions.md`: frontend part; `AGENTS.md`: frontend setup.

**Out of scope:** Telegram SDK, auth, any game UI.

**Acceptance criteria**
- Page shows "API: ok, DB: ok" against a running backend, and an error state
  when the backend is down.
- `ci` runs the frontend checks.

---

## 10. `/plan-to-jira` skill

Jira: TROP-11 · Depends on: TROP-8

**Goal:** future plans become Jira tickets in one reviewed step.

**Scope**
- `.claude/skills/plan-to-jira/SKILL.md`, invoked with a plan path: parse
  per-ticket sections; show the list to the human for approval; create the
  epic and tickets (type, description from the ticket template, dependency
  links); write `Jira: TROP-n` back into each section; skip sections that
  already have a key.

**Out of scope:** creating plans.

**Acceptance criteria**
- Re-running on an already-processed plan creates nothing.
- First real use: the Milestone 1 (Auth) plan.
