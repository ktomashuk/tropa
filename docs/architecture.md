# Architecture

Clean architecture, kept lean. The backend layers are below; the client is
described at the end.

## Layers

```
backend/src/tropa/
  domain/          entities, value objects, pure game rules, domain errors
  application/     use cases + the interfaces they need (repositories, clock, unit of work)
  infrastructure/  adapters: database, Telegram, settings; implements application interfaces
  presentation/    FastAPI app, routers, request/response schemas, wiring
```

| Layer | Holds | May import |
|---|---|---|
| `domain` | Game rules as plain Python: no I/O, no frameworks, no clock calls | standard library only |
| `application` | One module-level `async def` per use case (see [Use cases](#use-cases)); orchestrates domain objects through interfaces (`typing.Protocol`) | `domain` |
| `infrastructure` | Concrete implementations of application interfaces | `application`, `domain`, any library |
| `presentation` | HTTP: parse request → call a use case → map result/error to a response. Also the composition root that wires infrastructure into use cases. | everything below |

## The dependency rule

Imports only point **down** the table: `presentation → infrastructure → application →
domain`. (The spec draws infrastructure beside the core layers; here it is a
layer between `presentation` and `application` because `presentation` is the composition root
that wires infrastructure into use cases. The guarantee is the same:
`application` and `domain` never import `infrastructure`.)

On top of that, `domain` and `application` must not import FastAPI,
Starlette, Pydantic or SQLAlchemy, so the game rules stay framework-free and
trivially testable.

Both rules are checked by **import-linter** (contracts in
`backend/pyproject.toml`) as part of `make check`. A violation fails CI.

## Where code goes

| I need to… | Put it in |
|---|---|
| add or change a game rule (production, spending, limits) | `domain/` |
| add a user action (assign worker, join game) | `application/` use case, plus a `presentation/` route that calls it |
| talk to the database, Telegram, environment | `infrastructure/`, behind an interface defined in `application/` |
| add an HTTP endpoint | `presentation/` router, registered in `presentation/app.py` (`create_app`) |

## Domain layout

`domain/` has one package per concept (`domain/users/`, later `domain/games/`,
`domain/production/`), split by type inside:

| Module | Holds |
|---|---|
| `entities.py` | objects with identity (`User`) |
| `value_objects.py` | immutable values, equal by value and valid by construction (`UserId`, `DisplayName`, `ExternalIdentity`), plus their constants |
| `errors.py` | the concept's domain exceptions (`InvalidDisplayName`) |

A `domain/shared/` package appears only when a value object is genuinely used
by several concepts. Not used: top-level `entities/` / `value_objects/`
folders (one concept spread over several folders) or one file per class.

## Application entry point

`tropa.presentation.app:create_app()` builds the FastAPI app (an app factory, so tests
get a fresh app each time). `make run` serves it with uvicorn.

## Persistence

PostgreSQL 16 through SQLAlchemy 2 in async mode with the asyncpg driver
(`postgresql+asyncpg://` URLs).

| Piece | Where |
|---|---|
| Settings (`TROPA_DATABASE_URL`, …) | `infrastructure/settings.py` (pydantic-settings, `TROPA_` prefix) |
| Engine, session factory, DB ping | `infrastructure/db.py` |
| Wiring | `create_app(settings=None, *, clock=None)` builds the engine and session factory, puts `engine` (for `/health`) and `services` (see Dependency injection) on `app.state`, and disposes the engine on shutdown |
| Migrations | Alembic in `backend/migrations/` (`make migrate`); `env.py` reads the URL from settings |
| Local database | `docker-compose.yml` (`make db-up`) |
| Test database | a testcontainers Postgres per test session with migrations applied (`database_url` fixture in `backend/tests/conftest.py`; `empty_database_url` truncates all tables first, for tests that write rows) |

Schema changes go only through Alembic migrations. SQLAlchemy models live in
`infrastructure/orm.py`; `migrations/env.py` uses their metadata. A test runs
`alembic check`, which catches drift in tables, columns, types, keys and indexes,
but not CHECK constraints or server defaults (test those directly). `GET /health` returns
`{"status": "ok", "db": "ok"}`, or `"db": "error"` with status 503 when
`SELECT 1` fails or takes longer than 2 seconds.

## Ports and unit of work

Use cases depend on interfaces (`typing.Protocol`) in `application/ports.py`:
`Clock`, `UnitOfWork` and the repositories it exposes (`Users`, `SessionTokens`).
Infrastructure implements them (`SystemClock`, `SqlUnitOfWork`, `SqlUsers`,
`SqlSessionTokens`) and maps database rows to domain objects, so no SQLAlchemy
type crosses into `application/`. `SqlSessionTokens` stores only the SHA-256 hash
of a session token, never the token itself.

- **One unit of work per request, one transaction per use case.** `SqlUnitOfWork`
  opens one `AsyncSession` in `__aenter__` and builds the repositories on it.
  Use cases may run one after another on it, but not nested: entering it while
  active raises, and so does using it outside `async with`.
- **Explicit commit.** Writes persist only if the use case calls
  `await uow.commit()` inside the `async with` block. Leaving the block
  without it (normally or by an exception) rolls back.
- **Tests:** use cases run against `FakeUnitOfWork` and in-memory repositories
  (`tests/tropa_testing/fakes.py`, imported as `from tropa_testing.fakes import ...`;
  `committed` shows whether `commit()` was called). Shared test helpers live in
  `tests/tropa_testing/`.
  Repositories and `SqlUnitOfWork` are tested against real Postgres.

```python
async with uow:
    user = await uow.users.get_or_create_by_identity(identity, display_name)
    await uow.commit()
```

## Use cases

Every use case follows the same shape, so a new one reads like the existing ones.

- **A use case is a module-level `async def`**, not a class. Use cases are
  grouped by area in `application/<area>.py` (`application/auth.py`). Helpers
  shared between use cases are private module-level functions (`_name`).
- **Name:** an imperative verb phrase for what the user or system does
  (`log_in_with_dev_name`, `authenticate`, `log_out`); never a noun. Use one
  vocabulary per concept: "log in"/"log out", not "sign in". Variants are
  named `<verb>_with_<how>` (e.g. a later `log_in_with_telegram`).
- **Signature:** dependencies (ports from `application/ports.py`) first,
  positional; then `*`; then the input as keyword-only arguments. Call sites
  read `log_out(uow, token=token)`.
- **Transactions:** one `async with uow` block per use case; writes call
  `await uow.commit()` explicitly; read-only use cases never commit.
- **Results and errors:** return domain objects or a frozen `<Name>Result`
  dataclass (`LoginResult`); raise domain or `application/errors.py` errors,
  never HTTP ones. Mapping to HTTP stays in `presentation/` (see [Errors](#errors)).
- **Docstring:** one line saying what it does and any non-obvious rule
  (e.g. "logging out an unknown token is not an error").
- **Tests:** call the function directly with fakes from `tropa_testing.fakes`.

```python
async def log_out(uow: UnitOfWork, *, token: str) -> None:
    """End this session. Logging out an unknown, expired or revoked token is not an error."""
    async with uow:
        await uow.session_tokens.revoke(token)
        await uow.commit()
```

## Dependency injection

A hand-written composition root plus FastAPI `Depends`; no DI container.

- **App-wide objects** are built once in `create_app` (the composition root):
  settings, clock (`SystemClock` unless one is passed), session factory and
  Telegram verifier (`HmacTelegramInitDataVerifier`, or `None` without a bot
  token) go into a frozen `Services` dataclass on `app.state.services`.
- **Per-request objects** come from small provider functions in
  `presentation/dependencies.py`: `get_services` (the `Services` above) and
  `get_uow` (one `SqlUnitOfWork` per request). There are no per-use-case
  providers.
- **Routes call use-case functions directly** with the ports they get from
  those providers, as in [Use cases](#use-cases):
  `await log_out(uow, token=token)`.
- **Request and response models** (pydantic) live in `presentation/schemas.py`,
  named `<Something>InputModel` / `<Something>OutputModel`
  (`DevLoginInputModel`, `UserOutputModel`).
- **Protected routes** declare `user: Annotated[User, Depends(current_user)]`.
  It reads `Authorization: Bearer <token>` (via `bearer_token`) and answers
  401 `unauthorized` if the header is missing or malformed or the session is
  unknown, revoked or expired.
- **Tests** control time with `create_app(settings, clock=FakeClock(...))`;
  `app.dependency_overrides` stays available for anything else.

## Errors

Every error response has one JSON shape:

```json
{"error": {"code": "<snake_case>", "message": "<human text>"}}
```

Request validation errors from FastAPI (422 `validation_error`) add `"details"`: its list of
field errors. A mapped domain error (e.g. `InvalidDisplayName`, below) may also answer
`validation_error`, without `details`, so clients must not rely on `details` being present.
`presentation/errors.py` installs the exception handlers (`install_error_handlers`,
called in `create_app`):

| Raised | Status | `code` |
|---|---|---|
| `ApiError(status_code, code, message)` | as given | as given |
| a domain or application error in `ERROR_RESPONSES` (below) | from its row | from its row; `message` is `str(exc)` |
| `HTTPException` (incl. unknown route / wrong method) | its status | `not_found` (404), `method_not_allowed` (405), else `http_<status>` |
| `RequestValidationError` (bad body, query, …) | 422 | `validation_error`, plus `details` |
| anything else | 500 | `internal_error`; generic message, the exception is logged, never put in the body |

Domain and application code raise their own exceptions and know nothing about
HTTP. They reach HTTP only through `ERROR_RESPONSES` in `presentation/errors.py`,
one row per error type:

| Error | Status | `code` |
|---|---|---|
| `InvalidDisplayName` (`domain/users/errors.py`) | 422 | `validation_error` |
| `Unauthenticated` (`application/errors.py`) | 401 | `unauthorized` |
| `InvalidTelegramData` (`application/errors.py`) | 401 | `invalid_telegram_data` |
| `TelegramDataExpired` (`application/errors.py`) | 401 | `telegram_data_expired` |

- **Routes don't catch domain or application errors** to re-raise `ApiError`;
  they let them propagate (from the route body or a dependency) and the table
  answers. A new error that should reach clients means one new row.
- **`ApiError` is only for errors that exist at the HTTP level**, such as a
  malformed `Authorization` header or `telegram_not_configured`.
- **Unmapped means 500.** An error type not in the table answers 500
  `internal_error`, so a new domain error is never exposed by accident.
- **Mapped messages go to the client as-is**, so they must be safe to show:
  no IDs, tokens or internals.
- **Lookup follows the exception's MRO** (as Starlette does), so a subclass
  gets its parent's row unless it has its own. Don't add rows for built-in
  bases such as `ValueError`: they would map every unrelated `ValueError` too.

`GET /health` is the exception: its 503 keeps the `{"status": "ok", "db": "error"}`
body, because it is a status report, not a failed action.

## Key mechanics

Resource production uses lazy settlement (snapshot + rate, no server tick loop)
and row locking for spending. See `docs/specs/2026-12-04-tropa-mvp-design.md`
§5.1 (settlement) and §5.3 (unit of work, locking). This section will point to the code once it exists.

## Client

`frontend/` is a Vite + plain TypeScript app (spec §5.5) that talks to the
backend only over its JSON API. In development the Vite dev server proxies
`/api/*` to the API on port 8000 and strips the `/api` prefix, so the page and
the API share one origin and the backend needs no CORS.
