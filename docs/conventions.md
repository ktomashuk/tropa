# Conventions

Commit and PR rules are in `docs/workflow.md`.

## Python

- **Version:** 3.12. **Dependencies:** managed with `uv` (`uv add <pkg>`,
  `uv add --dev <pkg>`); `uv.lock` is committed.
- **Formatting and linting:** ruff, line length 100. `make format` fixes most
  issues. Rule sets are in `backend/pyproject.toml`.
- **Types:** mypy in strict mode for all code, including tests. Every function
  has full type hints; avoid `Any`. A `# type: ignore[code]` needs a comment
  saying why.
- **Layers:** follow `docs/architecture.md`. If import-linter complains, move
  the code; don't weaken the contract.
- **Naming:** modules and functions `snake_case`, classes `PascalCase`,
  constants `UPPER_CASE`. Use cases are named after the action
  (`AssignWorker`, `SpendShared`).
- **Errors:** domain rules raise specific domain exceptions (e.g.
  `InsufficientResources`); only `presentation/` turns them into HTTP responses.
- **Time:** never call `datetime.now()` in domain or application code; take a
  clock as a dependency so tests control time.
- **Pinned workarounds:** any version pin or constraint that works around a
  bug gets a comment saying what breaks and when to remove it.

## TypeScript / frontend

- **Version:** Node 26, pinned in `frontend/.nvmrc` and `engines` in
  `frontend/package.json`. **Dependencies:** npm; `package-lock.json` is
  committed. Add with `npm install --save-dev <pkg>` (or `--save` for runtime
  code) from `frontend/`; CI installs with `npm ci`.
- **No UI framework:** plain TypeScript and DOM APIs, minimal CSS.
- **Types:** `tsc --noEmit` in strict mode (plus `noUncheckedIndexedAccess`).
  Avoid `any`; data from the network is `unknown` until a runtime check
  narrows it, never a blind cast.
- **Linting:** ESLint flat config (`frontend/eslint.config.js`) with
  typescript-eslint `strictTypeChecked`. `make format` runs `eslint --fix`.
  No separate formatter.
- **TypeScript is held at 6.0.x** (`~6.0.3`): typescript-eslint 8 supports
  only `typescript <6.1`. Raise it once typescript-eslint's peer range
  allows a newer TypeScript.
- **Tests:** none yet. A test runner arrives with the first real client logic.

## Testing

- **Test-first:** write the failing test, see it fail for the right reason,
  then implement.
- **Layout:** `backend/tests/` mirrors `src/tropa/` (`tests/presentation/`,
  `tests/domain/`, …). Test files are `test_<module>.py`; test names say the
  behaviour: `test_spend_fails_when_balance_too_low`.
- **Shape:** arrange / act / assert, separated by blank lines; one behaviour per
  test.
- **Unit vs integration:** domain and application logic get fast unit tests
  with fakes. Database behaviour (queries, locking, migrations) is tested
  against a real Postgres: request the `database_url` fixture from
  `backend/tests/conftest.py`. Don't mock SQLAlchemy.
- **API tests:** use
  `with TestClient(create_app(Settings(database_url=...))) as client:`.
  The `with` block keeps one event loop for the whole client (pooled asyncpg
  connections are bound to it; without it requests can fail with "Event loop
  is closed") and runs the lifespan, which disposes the engine.
- **Concurrency:** anything that spends or changes shared state gets a test
  that runs parallel requests against a real database and asserts exactly the
  expected winners, no negative balances and no lost updates (spec §5.6).
- Test files may share a name across folders (`tests/presentation/test_games.py`,
  `tests/domain/test_games.py`); no `__init__.py` files are needed.
