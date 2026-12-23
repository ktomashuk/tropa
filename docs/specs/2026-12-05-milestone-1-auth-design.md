# Milestone 1 — Auth: Design

Date: 2026-12-05
Status: approved (2026-12-05)

Parent spec: `docs/specs/2026-12-04-tropa-mvp-design.md` (§5.2 User and
AuthIdentity, §5.4 API, §5.5 Client, §5.7 milestone 1). This document refines
that spec for milestone 1; where they differ, this one wins for auth.

## 1. Intent and why

Every later milestone (games, production, spending) needs to know **who is
calling**. Milestone 1 gives the backend users, two ways to sign in (a dev
login for local work and tests, Telegram `initData` for the real client), a
session token, and a "current user" dependency that any route can require.

It is also the **first milestone that uses all four layers for real**, so it
sets the patterns milestones 2–4 copy: repository and unit-of-work interfaces
in `application/`, their SQLAlchemy implementations in `infrastructure/`, an
injected clock, the current-user dependency, and the single JSON error shape.
Getting those patterns small and readable is half the point.

## 2. Goals, non-goals, anti-goals

### Goals

- `users`, `auth_identities` and `sessions` tables via Alembic.
- `POST /auth/dev` — sign in by name, only when dev login is enabled.
- `POST /auth/telegram` — sign in with Telegram `initData`, verified by HMAC
  with the bot token.
- `GET /me` — the protected endpoint that proves the chain works.
- `POST /auth/logout` — revoke the current session.
- One JSON error shape for every error response.
- The code-structure, DI and unit-of-work patterns (§5.8), documented in
  `docs/architecture.md` for later milestones.
- Client: dev login form → "Logged in as alice" + logout; tries Telegram first
  when `initData` is present.

### Non-goals

- Launching the Mini App inside Telegram, BotFather setup, tunnel, deep links
  (milestone 5). Telegram auth is proven by tests in this milestone.
- Google or other providers (the identity table already allows them).
- Rate limiting, account linking/merging, profile editing, allowlists — anyone
  who opens the bot gets an account.
- Cleaning up expired session rows (no background jobs in the MVP; expired
  rows are ignored on lookup and may accumulate).
- CSP / security headers (hosting time).

### Anti-goals

- A raw session token stored in the database.
- Dev login reachable in prod.
- Telegram data trusted without verifying its hash.
- Use cases that know whether tokens are DB rows or JWTs.

## 3. Constraints

- Everything in `AGENTS.md`, `docs/architecture.md`, `docs/conventions.md`:
  layer rules enforced by import-linter, mypy strict, test-first, real
  Postgres for DB tests, no `datetime.now()` in domain/application.
- Telegram Web runs a Mini App in an iframe on another origin, so cookies
  there are third-party cookies (`SameSite=None; Secure`, increasingly blocked
  by browsers). This rules out cookie-based sessions for us.

## 4. Approaches

### Session token — chosen: opaque token in a `sessions` table

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | Random opaque token; its SHA-256 hash stored in `sessions` with an expiry | One indexed lookup per request; revocable (logout works); no crypto config to get wrong | **Chosen** |
| B | Signed stateless token (JWT / itsdangerous) with `user_id` + `exp` | No table, no DB hit; can't revoke before expiry; JWT needs care with algorithms and keys | Not now |

Postgres is already in every request path, so B's "no DB hit" buys nothing.
The owner wants to keep **JWT possible later** (more auth providers, or for
interview practice), so tokens sit behind an application interface
(§5.3, `SessionTokens`): switching to JWT means one new infrastructure
adapter, no change to use cases or routes.

### Token storage on the client — chosen: memory in Telegram, `sessionStorage` for dev

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| | `localStorage` | Survives reloads; readable by any script, so an XSS bug lets an attacker steal a long-lived token; shared across tabs | Rejected |
| | `httpOnly` cookie | Not readable by JS; needs CSRF handling; third-party cookie inside Telegram Web (see §3) | Rejected |
| **✓** | In Telegram: **memory only**, re-sign-in from fresh `initData` on every launch. Dev login: **`sessionStorage`** | No session token in storage in the real client (raw `initData` is, see below); per-tab dev sessions let one browser play alice and bob side by side | **Chosen** |

Our code stores nothing in Telegram, but Telegram's own script keeps the launch
parameters, raw `initData` included, in that tab's `sessionStorage`. We accept
that: any script on the page can read `window.Telegram.WebApp.initData` anyway,
and the backend rejects `initData` older than 24 hours (§5.3). A reload reuses
the same `initData` (from the URL hash or that stored copy); only a new launch
brings a fresh one.

Regardless of storage, the real defence is not having XSS: user-supplied text
(display names now, game names later) is rendered with `textContent`, never
`innerHTML`.

## 5. Decided design

### 5.1 Data (one Alembic migration)

```
users
  id            uuid  pk  default gen_random_uuid()
  display_name  text  not null
  created_at    timestamptz not null

auth_identities
  provider          text  not null      -- 'telegram' | 'dev'
  provider_user_id  text  not null      -- Telegram user id as text; dev name
  user_id           uuid  not null  fk users(id)
  created_at        timestamptz not null
  primary key (provider, provider_user_id)

sessions
  token_hash  bytea  pk               -- sha256(raw token); raw token never stored
  user_id     uuid   not null  fk users(id)
  created_at  timestamptz not null
  expires_at  timestamptz not null
```

- UUID user ids (my call): not guessable/enumerable, and nothing needs ordering
  by id.
- SHA-256 rather than bcrypt/argon2 for the token hash: the token is 32 random
  bytes, so there is nothing to brute-force; a fast hash is the standard
  choice here.
- A `CHECK (provider IN ('telegram','dev'))` constraint (my call); adding a
  provider is a migration anyway.

### 5.2 Domain

Thin in this milestone; all of it in the `domain/users/` package (§5.8):

- Value objects:
  - `UserId` — `NewType` over `UUID`, so mypy catches a game id passed as a
    user id.
  - `AuthProvider` — `StrEnum`: `TELEGRAM`, `DEV`.
  - `ExternalIdentity(provider, provider_user_id)` — frozen dataclass.
  - `DisplayName` — frozen dataclass that validates itself, so any
    `DisplayName` is valid by construction. Constructors for each source:
    `DisplayName(...)` for dev input, `DisplayName.from_telegram(first, last,
    username, telegram_id)` for the fallback chain and truncation.
- Entity: `User(id: UserId, display_name: DisplayName)`.
- Display-name rule: trimmed, 1–32 characters. Dev names that are blank or
  longer than 32 are rejected (`InvalidDisplayName` → 422). Telegram names are
  never rejected (my call: a real user must not be locked out): longer ones
  are truncated to 32, and if nothing usable is left after the fallback chain
  (§5.3) the name becomes `Player <telegram id>`.
- Errors: `InvalidDisplayName`, and auth errors raised by application
  (`Unauthenticated`, `InvalidTelegramData`, `TelegramDataExpired`).

### 5.3 Application

Interfaces (`typing.Protocol`):

- `Clock` — `now() -> datetime` (aware, UTC).
- `UnitOfWork` — async context manager, one DB transaction per use case;
  exposes the repositories below and `commit()`. Leaving without commit rolls
  back.
- `Users` repository — `get_or_create_by_identity(identity: ExternalIdentity,
  display_name: DisplayName) -> User` and `get(user_id) -> User | None`. The first must be
  safe when two first-time sign-ins for the same identity race: exactly one
  user is created and both callers get it (e.g. `INSERT … ON CONFLICT DO
  NOTHING` then select). On an existing identity it updates `display_name`
  for Telegram (Telegram is the source of truth for the name); dev keeps it.
- `SessionTokens` — `issue(user_id, expires_at) -> str`,
  `resolve(token, now) -> UserId | None` (None if unknown or expired),
  `revoke(token)`. Today backed by the `sessions` table inside the same unit
  of work.
- `TelegramInitDataVerifier` — `verify(init_data: str) -> TelegramUser`
  (telegram id, first/last name, username, `auth_date`), raises
  `InvalidTelegramData` if the hash doesn't match or required fields are
  missing. Freshness is **not** its job (see `log_in_with_telegram`).

Use cases:

- `log_in_with_dev_name(uow, clock, *, name)` → find-or-create identity
  (`dev`, trimmed name) → issue a session valid **30 days** →
  `(token, expires_at, user)`. Same name, same user: that's how you fake two
  players locally.
- `log_in_with_telegram(uow, clock, verifier, *, init_data)` → verify →
  reject if `now - auth_date > 24h` (`TelegramDataExpired`) → find-or-create
  identity (`telegram`, user id), display name = `first_name [last_name]`,
  falling back to `username`, then to `Player <telegram id>` (§5.2) → issue a
  session valid **24 hours**.
- `authenticate(uow, clock, *, token)` → resolve → load user → `User`, or
  `Unauthenticated`.
- `log_out(uow, *, token)` → revoke. Logging out an already-invalid token is
  not an error (idempotent).

Lifetimes are constants in one place (`DEV_SESSION_TTL`,
`TELEGRAM_SESSION_TTL`, `TELEGRAM_INIT_DATA_MAX_AGE`).

### 5.4 Infrastructure

- SQLAlchemy models + `SqlUsers`, `SqlSessionTokens`, `SqlUnitOfWork`
  (wrapping the existing `session_factory`).
- `SystemClock`.
- `HmacTelegramInitDataVerifier(bot_token)` per Telegram's "Validating data
  received via the Mini App" docs: `secret_key = HMAC_SHA256(key="WebAppData",
  msg=bot_token)`; data-check-string = all received fields except `hash`,
  sorted by key, `key=value` joined with `\n`; compare
  `hex(HMAC_SHA256(secret_key, data_check_string))` to `hash` with
  `hmac.compare_digest`. The builder confirms the field list against the
  current Telegram docs.
- Tokens: `secrets.token_urlsafe(32)`; stored as `sha256(token)`.

Settings (`infrastructure/settings.py`):

- `TROPA_DEV_LOGIN: bool = False`. If `env == "prod"` and it is true, startup
  fails (same pattern as the missing DB URL).
- `TROPA_TELEGRAM_BOT_TOKEN: str = ""`. Required in prod (startup fails if
  blank). Outside prod, if blank, `/auth/telegram` returns 503
  `telegram_not_configured`.
- `make run` / `make dev` set `TROPA_DEV_LOGIN=1`; `backend/.env.example`
  documents both new variables.

### 5.5 Presentation (HTTP API)

All JSON. Token travels as `Authorization: Bearer <token>`.

| Endpoint | Request | Success | Errors |
|---|---|---|---|
| `POST /auth/dev` | `{"name": "alice"}` | 200 `{token, expires_at, user: {id, display_name}}` | 404 `not_found` when dev login is off (the route behaves as if absent); 422 `validation_error` for a bad name |
| `POST /auth/telegram` | `{"init_data": "<raw query string>"}` | 200, same body | 401 `invalid_telegram_data`, 401 `telegram_data_expired`, 503 `telegram_not_configured` |
| `GET /me` | bearer | 200 `{id, display_name}` | 401 `unauthorized` |
| `POST /auth/logout` | bearer | 204 | 401 `unauthorized` if no bearer header at all |

- A FastAPI dependency `current_user` reads the bearer token, runs
  `authenticate`, and raises the 401. Later milestones just declare it.
- **Error shape** for every error, including FastAPI's own 404/405/422 and
  unhandled 500s (`internal_error`, no details leaked):
  `{"error": {"code": "<snake_case>", "message": "<human text>"}}`. 422 may
  add `"details"` with the field errors. Implemented with exception handlers
  in `create_app`; domain/application errors map to codes only in
  presentation.
- **Exception (my call): `/health` keeps its current body**
  (`{"status": "ok", "db": "error"}` with 503). It is a status report that
  monitors and the client read, not an error from an action; changing it
  would touch `health.ts` and `docs/architecture.md` for no gain. A test pins
  this down.
- `create_app` wires settings → verifier, clock, unit-of-work factory onto
  `app.state` or dependencies, keeping it the single composition root.

### 5.6 Client

- On load: if `window.Telegram?.WebApp?.initData` is non-empty, call
  `/auth/telegram` and keep the token in memory. Else, if a dev token is in
  `sessionStorage`, call `/me` with it (drop it on 401). Else show the dev
  login form.
- The Telegram WebApp script is loaded in `index.html`; outside Telegram its
  `initData` is empty, so the dev path runs.
- Logged in: "Logged in as <name>" (set with `textContent`).
- Dev mode only: a Logout button (calls `/auth/logout`, clears storage, shows
  the form). In Telegram mode there is **no Logout button** (my call): the
  identity is the Telegram account, and a dead dev form would strand the
  user.
- Telegram sign-in fails (401 / 503 / network): show "Couldn't sign in with
  Telegram" plus a Retry button that calls `/auth/telegram` again; never fall
  through to the dev form (my call). If `initData` was too old, a retry won't
  help, so the message says to close and reopen the app.
- If dev login is off (404), the form shows "Dev login is disabled".
- The existing `/health` status line stays.
- First real client logic, so the client gets a test runner (Vitest — my call)
  for the auth flow decisions (which path to take, storage handling) with
  `fetch` and storage faked. `make check` runs it.

### 5.7 Testing

- Domain/application: unit tests with fakes and a fake clock — name rules,
  TTLs, Telegram freshness boundary (exactly 24h vs just over), logout
  idempotence, unknown/expired token → `Unauthenticated`.
- Telegram verifier: a known-good payload built in the test with a fake bot
  token; tampered field, wrong bot token, missing `hash`, missing `user` all
  rejected.
- DB (real Postgres): migration applies; `get_or_create_by_identity` returns
  the same user twice; **concurrent first sign-ins for one identity create
  exactly one user**; session resolve respects `expires_at`; revoke works.
- API: each row of the table in §5.5, including the error shape for an
  unknown route and a 422; dev login off → 404; settings validation for prod;
  `/health` 503 body unchanged.

### 5.8 Code structure and patterns

These are the patterns milestones 2–4 copy; this milestone also records them
in `docs/architecture.md`.

**Layout**

```
backend/src/tropa/
  domain/
    users/
      entities.py        User
      value_objects.py   UserId, DisplayName, AuthProvider, ExternalIdentity
      errors.py          InvalidDisplayName
  application/
    ports.py             Clock, UnitOfWork, Users, SessionTokens, TelegramInitDataVerifier
    errors.py            Unauthenticated, InvalidTelegramData, TelegramDataExpired
    auth.py              log_in_with_dev_name, log_in_with_telegram, authenticate, log_out (+ TTL constants)
  infrastructure/
    orm.py               SQLAlchemy models
    repositories.py      SqlUsers, SqlSessionTokens
    unit_of_work.py      SqlUnitOfWork
    telegram.py          HmacTelegramInitDataVerifier
    clock.py             SystemClock
  presentation/
    dependencies.py      Services, get_uow, current_user
    errors.py            error shape + exception handlers
    auth.py, me.py       routers
```

- **Domain: a package per concept, split by type inside** (`entities.py`,
  `value_objects.py`, `errors.py`). Later: `domain/games/` (M2),
  `domain/production/` (M3). A `domain/shared/` appears only when a value
  object is genuinely used by several concepts. Not chosen: top-level
  `entities/` / `value_objects/` folders (one concept spread over several
  folders) and one file per class.
- **Application: a module per concept** (`auth.py`, later `games.py`); ports
  stay in one `ports.py` until it grows.
- **Auth errors live in `application/errors.py`**, not in `auth.py` next to
  the use cases: the Telegram verifier in infrastructure raises
  `InvalidTelegramData`, so the errors must be importable without the use
  cases (changed in TROP-19).

**Dependency injection — hand-written composition root + FastAPI `Depends`**

- `create_app(settings=None, *, clock=None)` builds the app-wide objects once
  — settings, clock (default `SystemClock`), Telegram verifier (or none if no
  bot token), session factory — into a plain `Services` dataclass on
  `app.state`.
- Per-request `Depends` providers in `presentation/dependencies.py` supply
  `Services`, the unit of work and `current_user`. Routes call the use-case
  functions directly; there are no per-use-case providers.
- Use cases are plain async functions: ports first, input keyword-only; see
  [`docs/architecture.md` "Use cases"](../architecture.md#use-cases).
- API tests control time with `create_app(settings, clock=FakeClock(...))`;
  `app.dependency_overrides` stays available for anything else.
- Not chosen: a DI container (dishka, dependency-injector). Another framework
  to read for ~6 dependencies; reconsider if the graph gets large.

**Unit of work**

- Protocol in `application/ports.py`: async context manager exposing `users`
  and `session_tokens` repositories and `commit()`. One instance per request, one
  transaction per use case.
- **Explicit commit**: leaving the `async with` block without `commit()` rolls
  back. A forgotten commit writes nothing and tests catch it immediately; it
  also keeps M4's lock → settle → check → deduct → commit visible in one
  block.
- `SqlUnitOfWork` opens one `AsyncSession` in `__aenter__`, builds
  `SqlUsers` / `SqlSessionTokens` on it, rolls back in `__aexit__`.
- Use-case tests use a `FakeUnitOfWork` with in-memory repositories (no
  Postgres); repository and UoW behaviour is tested against real Postgres.
- Not chosen: no UoW, with a `Depends` that commits after the route returns —
  it hides the transaction boundary in the HTTP layer.

```python
async def log_in_with_dev_name(uow: UnitOfWork, clock: Clock, *, name: str) -> LoginResult:
    display_name = DisplayName(name.strip())
    async with uow:
        user = await uow.users.get_or_create_by_identity(
            ExternalIdentity(AuthProvider.DEV, display_name.value), display_name
        )
        expires_at = clock.now() + DEV_SESSION_TTL
        token = await uow.session_tokens.issue(user.id, expires_at)
        await uow.commit()
    return LoginResult(token, expires_at, user)
```

## 6. Left to the builder

- Exact method signatures beyond those above.
- How `/auth/telegram` handles `initData` fields it doesn't use.
- Error `message` texts; ticket slicing (planned next, in
  `docs/plans/`).
