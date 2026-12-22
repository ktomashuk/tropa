# Milestone 1 — Auth

Date: 2026-12-05
Status: approved (2026-12-05)
Epic: Milestone 1 — Auth (Jira: TROP-13)
Type: Task

Spec: `docs/specs/2026-12-05-milestone-1-auth-design.md` (approved
2026-12-05), refining `docs/specs/2026-12-04-tropa-mvp-design.md` §5.7
milestone 1. Every ticket's implementer reads the spec section its Notes
name; the spec wins over this plan if they disagree.

**Outcome:** users sign in with the dev login (and, proven by tests, with
Telegram `initData`); any route can require the current user; the client
shows who you are. Milestones 2–4 copy the patterns set here (domain
packages, ports, unit of work, DI, error shape).

**Order and dependencies.** Every ticket from 2 on runs via `/work-ticket`.

```
1 spec+plan
├─ 2 error shape ──────────────────────────┐
└─ 3 users domain → 4 UoW + Users repo → 5 session tokens → 6 auth use cases ─┬→ 7 dev login API (also needs 2) ─┬→ 10 client auth logic → 11 sign-in screen
                                                                              └→ 8 Telegram verifier ──────────────┴→ 9 Telegram login API
```

## Global constraints

- Layers and imports per `docs/architecture.md`; import-linter contracts are
  never weakened. `domain`/`application` import no FastAPI, Starlette,
  Pydantic or SQLAlchemy.
- mypy strict everywhere; no `datetime.now()` in domain/application — time
  comes from `Clock`.
- Datetimes are timezone-aware UTC end to end (`timestamptz` columns).
- Raw session tokens are never stored or logged; only `sha256(token)`.
- Error responses always use `{"error": {"code", "message"[, "details"]}}`,
  except `GET /health`, whose body stays as it is.
- User-supplied text in the client is rendered with `textContent`, never
  `innerHTML`.
- Constants, exact values: `MAX_DISPLAY_NAME_LENGTH = 32`,
  `DEV_SESSION_TTL = timedelta(days=30)`,
  `TELEGRAM_SESSION_TTL = timedelta(hours=24)`,
  `TELEGRAM_INIT_DATA_MAX_AGE = timedelta(hours=24)`.

## Review focus

Inputs the spec implies but doesn't spell out; each has a test in the ticket
named.

1. Malformed `Authorization` headers (`Token x`, `Bearer` with no token,
   lowercase `bearer x`, extra spaces) → 401 `unauthorized`, never 500
   (ticket 7). Scheme match is case-insensitive per RFC 7235.
2. Malformed `init_data` (not a query string, no `hash`, no `user`, `user`
   not JSON, non-integer `auth_date`) → `InvalidTelegramData`, never a 500
   (ticket 8).
3. Telegram names with non-ASCII characters and URL-encoded values: the HMAC
   is computed over the **decoded** values, and a Cyrillic/emoji name
   round-trips (ticket 8).
4. Session expiry at the boundary: a token is valid while `now <
   expires_at` and invalid at `now == expires_at`; aware datetimes from
   Postgres compare correctly with the clock (ticket 5).
5. Dev names differing only in case or surrounding spaces: `" alice "` and
   `"alice"` are the same user; `"Alice"` and `"alice"` are different users
   (case-sensitive, my call — dev only) (ticket 6).

---

## 1. Add Milestone 1 auth spec and plan

Jira: TROP-14 · Depends on: —

**Goal:** get the approved auth design and this plan into `main`, with Jira
keys, so tickets 2–11 can start.

**Scope**
- `docs/specs/2026-12-05-milestone-1-auth-design.md`.
- This plan, with Jira keys written back by `/plan-to-jira`.

**Out of scope:** any code.

**Acceptance criteria**
- The plan in `main` has a Jira key for the epic and every ticket.
- The spec in `main` says `Status: approved (2026-12-05)`.

---

## 2. Consistent JSON error shape

Jira: TROP-15 · Depends on: 1 · Run via `/work-ticket`

**Goal:** every error the API returns has one shape, so clients and later
milestones handle errors one way.

**Scope**
- `presentation/errors.py`:
  - `class ApiError(Exception)` with `__init__(self, status_code: int, code:
    str, message: str)`; routes raise it for their own errors.
  - `def install_error_handlers(app: FastAPI) -> None`, called in
    `create_app`. Handlers for `ApiError`, Starlette `HTTPException`
    (404 → `not_found`, 405 → `method_not_allowed`, other statuses →
    `http_<status>`), `RequestValidationError` (422 → `validation_error`
    with `"details"`: FastAPI's error list), and any other exception (500 →
    `internal_error`, generic message, no exception text in the body; the
    exception is logged).
  - Body: `{"error": {"code": "...", "message": "..."}}`, plus `"details"`
    only for 422.
- `docs/architecture.md`: a short "Errors" section (shape, `ApiError`, the
  `/health` exception, "domain/application errors are mapped to codes only in
  `presentation/`").

**Out of scope:** auth errors (tickets 7, 9); changing `/health`.

**Acceptance criteria** (tests in `tests/presentation/test_errors.py`)
- `GET /nope` → 404 `{"error": {"code": "not_found", ...}}`.
- Wrong method on `/health` → 405 `method_not_allowed`.
- A test-only route with a typed body sent bad JSON → 422
  `validation_error` with `details`.
- A test-only route raising `RuntimeError("secret")` → 500 `internal_error`,
  and `"secret"` is not in the response body (use
  `TestClient(app, raise_server_exceptions=False)`).
- A test-only route raising `ApiError(409, "conflict_x", "msg")` → 409 with
  that code and message.
- `GET /health` with the DB down still returns 503 `{"status": "ok", "db":
  "error"}` (existing test keeps passing unchanged).

**Notes:** spec §5.5 "Error shape" and the `/health` exception. Test-only
routes are added to an app built in the test, not to `create_app`.

---

## 3. Users domain: value objects and entity

Jira: TROP-16 · Depends on: 1 · Run via `/work-ticket`

**Goal:** the user concept as plain, framework-free Python, with names valid
by construction.

**Scope**
- Package `domain/users/` (first use of the "package per concept, split by
  type" layout):
  - `value_objects.py`:
    - `UserId = NewType("UserId", UUID)`.
    - `class AuthProvider(StrEnum)`: `TELEGRAM = "telegram"`, `DEV = "dev"`.
    - `@dataclass(frozen=True) class ExternalIdentity`: `provider:
      AuthProvider`, `provider_user_id: str`.
    - `@dataclass(frozen=True) class DisplayName`: `value: str`;
      `__post_init__` raises `InvalidDisplayName` unless `1 <= len(value) <=
      MAX_DISPLAY_NAME_LENGTH` and `value == value.strip()`.
    - `@classmethod DisplayName.from_telegram(cls, first_name: str,
      last_name: str | None, username: str | None, telegram_id: int) ->
      DisplayName`: `"first last"` (or `first`) stripped; else `username`
      stripped; else `f"Player {telegram_id}"`. Truncate to 32, then strip
      again. Never raises.
  - `entities.py`: `@dataclass(frozen=True) class User`: `id: UserId`,
    `display_name: DisplayName`.
  - `errors.py`: `class InvalidDisplayName(ValueError)`.
  - `MAX_DISPLAY_NAME_LENGTH = 32` in `value_objects.py`.
- `docs/architecture.md`: "Domain layout" paragraph (package per concept;
  `entities.py` / `value_objects.py` / `errors.py`; `domain/shared/` only
  when genuinely shared).

**Out of scope:** persistence, use cases.

**Acceptance criteria** (tests in `tests/domain/users/test_value_objects.py`)
- `DisplayName("alice")` ok; `""`, `" alice"`, `"a" * 33` raise
  `InvalidDisplayName`; `"a" * 32` ok; `"Ж" * 32` ok (the limit counts
  characters, not bytes).
- `from_telegram("Ann", "Lee", None, 1).value == "Ann Lee"`;
  `("Ann", None, "ann_l", 1) → "Ann"`; `("  ", None, "ann_l", 1) → "ann_l"`;
  `("  ", None, None, 42) → "Player 42"`; a 40-char first name → 32 chars,
  no trailing space when the cut lands after a space.

**Notes:** spec §5.2, §5.8.

---

## 4. Unit of work and Users repository

Jira: TROP-17 · Depends on: 3 · Run via `/work-ticket`

**Goal:** the persistence pattern every later milestone copies: ports in
`application/`, one transaction per use case, SQLAlchemy behind them.

**Scope**
- `application/ports.py`:
  - `class Clock(Protocol)`: `def now(self) -> datetime` (aware UTC).
  - `class Users(Protocol)`:
    `async def get_or_create_by_identity(self, identity: ExternalIdentity,
    display_name: DisplayName) -> User` and
    `async def get(self, user_id: UserId) -> User | None`.
  - `class UnitOfWork(Protocol)`: attribute `users: Users`;
    `async def __aenter__(self) -> Self`;
    `async def __aexit__(self, exc_type: type[BaseException] | None, exc:
    BaseException | None, tb: TracebackType | None) -> None`;
    `async def commit(self) -> None`.
- Alembic migration: `users` and `auth_identities` exactly as spec §5.1
  (incl. `CHECK (provider IN ('telegram','dev'))`, PK `(provider,
  provider_user_id)`, FK to `users`).
- `infrastructure/orm.py` (models), `infrastructure/repositories.py`
  (`SqlUsers(session: AsyncSession)`), `infrastructure/unit_of_work.py`
  (`SqlUnitOfWork(session_factory: async_sessionmaker[AsyncSession])`: opens
  a session in `__aenter__`, builds `users`, rolls back and closes in
  `__aexit__`), `infrastructure/clock.py` (`SystemClock`).
- `get_or_create_by_identity`: insert user + identity with `INSERT … ON
  CONFLICT (provider, provider_user_id) DO NOTHING`, then select the user by
  identity. For `TELEGRAM`, an existing user's `display_name` is updated to
  the given one; for `DEV` it is left as is. The orphan `users` row a losing
  racer might insert must not survive (e.g. insert the identity first under a
  generated id, or do both in one CTE) — builder's choice, test-proven.
- `tests/tropa_testing/fakes.py` (imported as
  `from tropa_testing.fakes import ...`): `FakeClock` (settable `now`),
  `FakeUsers`, `FakeUnitOfWork` (records whether `commit` was called).
  Ticket 5 extends them.
- `docs/architecture.md`: "Ports and unit of work" paragraph (Protocols in
  `application/ports.py`, explicit `commit()`, no commit = rollback, one
  instance per request).

**Out of scope:** sessions (ticket 5), use cases (ticket 6).

**Acceptance criteria** (real Postgres, `tests/infrastructure/`)
- Migration upgrades and downgrades cleanly.
- Same identity twice → same `User`; different providers with the same
  `provider_user_id` → different users.
- Telegram re-sign-in with a new name updates `display_name`; dev keeps the
  first name.
- **Race:** 10 concurrent `get_or_create_by_identity` calls for one new
  identity, each in its own `SqlUnitOfWork` → all return the same user id;
  exactly one `users` row and one `auth_identities` row exist.
- Leaving `async with SqlUnitOfWork(...)` without `commit()` persists
  nothing.

**Notes:** spec §5.1, §5.3, §5.8 "Unit of work".

---

## 5. Session tokens store

Jira: TROP-18 · Depends on: 4 · Run via `/work-ticket`

**Goal:** opaque, revocable session tokens behind a port, so a JWT adapter
could replace them later without touching use cases.

**Scope**
- `application/ports.py`: `class SessionTokens(Protocol)`:
  `async def issue(self, user_id: UserId, expires_at: datetime) -> str`;
  `async def resolve(self, token: str, now: datetime) -> UserId | None`
  (None if unknown or `now >= expires_at`); `async def revoke(self, token:
  str) -> None` (no-op if unknown). `UnitOfWork` gains `sessions:
  SessionTokens`.
- Alembic migration: `sessions` table exactly as spec §5.1.
- `SqlSessionTokens(session: AsyncSession)` in `infrastructure/
  repositories.py`: token = `secrets.token_urlsafe(32)`, stored as
  `hashlib.sha256(token.encode()).digest()`. `SqlUnitOfWork` builds it.
- `FakeSessionTokens` in `tests/tropa_testing/fakes.py`, wired into
  `FakeUnitOfWork`.

**Out of scope:** expired-row cleanup; use cases.

**Acceptance criteria** (real Postgres)
- `issue` then `resolve` (before expiry) → the user id.
- `resolve` at exactly `expires_at` → None; one microsecond before → the
  user id.
- `resolve` of an unknown token, and after `revoke` → None; `revoke` of an
  unknown token doesn't raise.
- The `sessions` table never contains the raw token (assert the stored
  bytes equal `sha256(token)` and differ from `token.encode()`).
- Two `issue` calls for one user → two different tokens, both resolve.

**Notes:** spec §4 (session token), §5.1, §5.3.

---

## 6. Auth use cases: dev login, current user, logout

Jira: TROP-19 · Depends on: 5 · Run via `/work-ticket`

**Goal:** the sign-in rules as application code, testable without HTTP or a
database.

**Scope**
- `application/errors.py`: `class Unauthenticated(Exception)`,
  `class InvalidTelegramData(Exception)`, `class
  TelegramDataExpired(Exception)` (a refinement of spec §5.8, which put them
  in `auth.py`: the Telegram verifier in ticket 8 raises one, and both
  tickets need it).
- `application/auth.py`:
  - Constants `DEV_SESSION_TTL`, `TELEGRAM_SESSION_TTL`,
    `TELEGRAM_INIT_DATA_MAX_AGE` (values in Global constraints).
  - `@dataclass(frozen=True) class LoginResult`: `token: str`,
    `expires_at: datetime`, `user: User`.
  - `class DevLogin`: `__init__(self, uow: UnitOfWork, clock: Clock)`;
    `async def __call__(self, name: str) -> LoginResult`. Name →
    `DisplayName(name.strip())` (raises `InvalidDisplayName`); identity
    `ExternalIdentity(AuthProvider.DEV, display_name.value)`; session for
    `DEV_SESSION_TTL`; commit.
  - `class CurrentUser`: `__init__(self, uow: UnitOfWork, clock: Clock)`;
    `async def __call__(self, token: str) -> User`; raises
    `Unauthenticated` for unknown/expired tokens or a missing user.
  - `class Logout`: `__init__(self, uow: UnitOfWork)`;
    `async def __call__(self, token: str) -> None`; revoke and commit;
    idempotent.
- Use the shape of the `DevLogin` example in spec §5.8.

**Out of scope:** `TelegramLogin` (ticket 9); HTTP.

**Acceptance criteria** (`tests/application/test_auth.py`, fakes only)
- `DevLogin("alice")` → `expires_at == clock.now() + 30 days`, user name
  `alice`, `commit` called.
- `DevLogin(" alice ")` and `DevLogin("alice")` → same user;
  `DevLogin("Alice")` → a different user.
- `DevLogin("   ")` raises `InvalidDisplayName`; nothing committed.
- `CurrentUser(token)` → the user; after advancing the clock 30 days →
  `Unauthenticated`; garbage token → `Unauthenticated`.
- `Logout(token)` then `CurrentUser(token)` → `Unauthenticated`; `Logout`
  twice doesn't raise.

**Notes:** spec §5.3, §5.8.

---

## 7. Dev login API, current user and DI wiring

Jira: TROP-20 · Type: Story · Depends on: 2, 6 · Run via `/work-ticket`

**Goal:** a developer can sign in as anyone locally, and every later route
can require the current user with one dependency.

**Scope**
- Settings: `dev_login: bool = False` (`TROPA_DEV_LOGIN`); `env == "prod"`
  with `dev_login` true fails validation. `backend/.env.example` documents
  it. `make run` (and so `make dev`) sets `TROPA_DEV_LOGIN=1`.
- `presentation/dependencies.py`:
  - `@dataclass(frozen=True) class Services`: `settings: Settings`,
    `clock: Clock`, `session_factory: async_sessionmaker[AsyncSession]`.
  - `def get_services(request: Request) -> Services`, `def get_uow(...) ->
    UnitOfWork`, providers for `DevLogin`, `CurrentUser`, `Logout`.
  - `async def current_user(...) -> User`: parses `Authorization: Bearer
    <token>` (scheme case-insensitive); missing/malformed header or
    `Unauthenticated` → `ApiError(401, "unauthorized", ...)`.
  - `def bearer_token(...) -> str` used by `current_user` and logout.
- `create_app(settings: Settings | None = None, *, clock: Clock | None =
  None)`: builds `Services` (default `SystemClock()`) into
  `app.state.services`; keeps `engine`/`session_factory` usage of `/health`
  working.
- Routers: `presentation/auth.py` — `POST /auth/dev` (registered only when
  `settings.dev_login`), `POST /auth/logout` (204);
  `presentation/me.py` — `GET /me`.
  Response schemas: `UserOutputModel {id: UUID, display_name: str}`,
  `LoginOutputModel {token: str, expires_at: datetime, user: UserOutputModel}`.
  `InvalidDisplayName` → 422 `validation_error`.
- `docs/architecture.md`: "Dependency injection" paragraph (composition root
  builds `Services`; per-request `Depends` providers; use cases as classes;
  `create_app(clock=...)` in tests; `current_user` for protected routes).
- `AGENTS.md`: mention `TROPA_DEV_LOGIN` in the Database/config paragraph.

**Out of scope:** Telegram (ticket 9); client (tickets 10–11).

**Acceptance criteria** (`tests/presentation/test_auth.py`, real Postgres)
- `POST /auth/dev {"name": "alice"}` → 200 with `token`, `expires_at`,
  `user.display_name == "alice"`; same name again → same `user.id`.
- `GET /me` with that token → 200 `{id, display_name}`.
- `GET /me` with no header, `Token x`, `Bearer` alone, `Bearer  ` (spaces),
  an unknown token → 401 `unauthorized` in the error shape;
  `bearer <valid>` → 200.
- With `create_app(..., clock=FakeClock(t))`: sign in, move clock past 30
  days, `GET /me` → 401.
- `POST /auth/logout` → 204; then `GET /me` → 401; logout with no header →
  401.
- `POST /auth/dev {"name": "   "}` → 422 `validation_error`.
- Dev login off (default settings) → `POST /auth/dev` 404 `not_found`.
- `Settings(env="prod", database_url=..., dev_login=True)` raises.
- Manual: `make dev`, `curl` sign-in and `/me` through `/api` work.

**Notes:** spec §5.4 (settings), §5.5, §5.8 "Dependency injection".

---

## 8. Telegram initData verifier

Jira: TROP-21 · Depends on: 6 · Run via `/work-ticket`

**Goal:** trust a Telegram user's identity only after checking Telegram's
signature.

**Scope**
- `application/ports.py`:
  - `@dataclass(frozen=True) class TelegramUser`: `id: int`, `first_name:
    str`, `last_name: str | None`, `username: str | None`, `auth_date:
    datetime` (aware UTC).
  - `class TelegramInitDataVerifier(Protocol)`: `def verify(self,
    init_data: str) -> TelegramUser`; raises `InvalidTelegramData`.
- `infrastructure/telegram.py`: `HmacTelegramInitDataVerifier(bot_token:
  str)` per spec §5.4: parse with `urllib.parse.parse_qsl(init_data,
  strict_parsing=True)` (decoded values); data-check-string = every field
  except `hash`, sorted by key, `key=value` joined by `\n`; `secret_key =
  hmac.new(b"WebAppData", bot_token.encode(), sha256).digest()`; compare
  `hmac.new(secret_key, dcs.encode(), sha256).hexdigest()` to `hash` with
  `hmac.compare_digest`. Confirm against the current Telegram Mini Apps docs
  ("Validating data received via the Mini App") and note in the PR anything
  that differs. Freshness is **not** checked here.
- `tests/telegram_helpers.py`: `sign_init_data(fields: dict[str, str],
  bot_token: str) -> str`, mirroring the algorithm and URL-encoding values;
  reused by ticket 9's API tests.

**Out of scope:** freshness and the endpoint (ticket 9).

**Acceptance criteria** (`tests/infrastructure/test_telegram.py`)
- A correctly signed payload → `TelegramUser` with the right id, names,
  username and `auth_date`.
- Signed with a different bot token → `InvalidTelegramData`.
- Any field changed after signing → `InvalidTelegramData`.
- Missing `hash`, missing `user`, `user` not JSON, `user` without `id`,
  non-integer `auth_date`, a string that isn't a query string →
  `InvalidTelegramData` (no other exception type escapes).
- A user named `Иван 🚀` with URL-encoded values verifies and round-trips.
- Extra unknown fields (e.g. `query_id`, `signature`) are part of the
  check string and don't break verification.

**Notes:** spec §5.3, §5.4; review focus 2–3.

---

## 9. Telegram login API

Jira: TROP-22 · Type: Story · Depends on: 7, 8 · Run via `/work-ticket`

**Goal:** a Telegram user gets a session from `initData`, ready for the Mini
App launch in milestone 5.

**Scope**
- `application/auth.py`: `class TelegramLogin`: `__init__(self, uow:
  UnitOfWork, clock: Clock, verifier: TelegramInitDataVerifier)`;
  `async def __call__(self, init_data: str) -> LoginResult`. Verify; raise
  `TelegramDataExpired` if `clock.now() - auth_date >
  TELEGRAM_INIT_DATA_MAX_AGE`; identity `(TELEGRAM, str(user.id))`; name via
  `DisplayName.from_telegram`; session for `TELEGRAM_SESSION_TTL`; commit.
- Settings: `telegram_bot_token: str = ""` (`TROPA_TELEGRAM_BOT_TOKEN`);
  blank in prod fails validation. `.env.example` documents it.
- `Services` gains `telegram_verifier: TelegramInitDataVerifier | None`
  (None when the token is blank); `create_app` builds it.
- `POST /auth/telegram {"init_data": str}` → 200 `LoginOutputModel`;
  `InvalidTelegramData` → 401 `invalid_telegram_data`;
  `TelegramDataExpired` → 401 `telegram_data_expired`; no verifier → 503
  `telegram_not_configured`.

**Out of scope:** BotFather, tunnel, launching in Telegram (milestone 5).

**Acceptance criteria**
- Use case (fakes, `FakeTelegramVerifier`): `auth_date` exactly 24h ago →
  ok; 24h + 1s → `TelegramDataExpired`; session expires 24h after now;
  second sign-in with a changed name updates the name.
- API (real Postgres, real verifier with a test bot token, payloads from
  `tests/telegram_helpers.py`): valid →
  200 and `GET /me` works with the token; tampered → 401
  `invalid_telegram_data`; stale → 401 `telegram_data_expired`; app built
  without a bot token → 503 `telegram_not_configured`.
- `Settings(env="prod", database_url=..., telegram_bot_token="")` raises.

**Notes:** spec §5.3, §5.4, §5.5.

---

## 10. Client test runner and auth flow logic

Jira: TROP-23 · Depends on: 7 · Run via `/work-ticket`

**Goal:** the client's sign-in decisions as tested TypeScript, separate from
the DOM.

**Scope**
- Vitest as a dev dependency; `npm test` (`vitest run`); `make test-web`
  added to `make check` (and so CI); `docs/conventions.md` "Tests" line
  updated; `AGENTS.md` check list mentions it.
- `frontend/src/auth.ts` (no DOM access):
  - `interface AuthEnv { fetch: typeof fetch; storage: Pick<Storage,
    "getItem" | "setItem" | "removeItem">; telegramInitData: string }`.
  - `interface Me { id: string; displayName: string }`.
  - `type AuthState = { kind: "signed-in"; mode: "telegram" | "dev"; token:
    string; me: Me } | { kind: "needs-dev-login" } | { kind:
    "telegram-failed"; canRetry: boolean }`.
  - `startAuth(env: AuthEnv): Promise<AuthState>`: non-empty
    `telegramInitData` → `POST /api/auth/telegram` (token kept only in the
    returned state, never in storage); else a stored dev token →
    `GET /api/me` (on 401, remove it → `needs-dev-login`); else
    `needs-dev-login`. Telegram failure: `telegram_data_expired` →
    `canRetry: false`; any other error or network failure → `canRetry:
    true`.
  - `devLogin(env, name: string): Promise<{ kind: "signed-in", ... } | {
    kind: "dev-login-disabled" } | { kind: "error"; message: string }>`:
    404 → `dev-login-disabled`; 422 → `error` with the server's message;
    success stores the token in `storage` under `"tropa.devToken"`.
  - `logout(env, token: string): Promise<void>`: `POST /api/auth/logout`,
    removes the stored token even if the request fails.
  - Responses are `unknown` until a type guard narrows them (as in
    `health.ts`).

**Out of scope:** DOM, `index.html`, the Telegram script tag (ticket 11).

**Acceptance criteria** (`frontend/src/auth.test.ts`, fake `fetch` and
storage)
- Telegram initData present → calls `/api/auth/telegram`, state
  `signed-in`/`telegram`, storage untouched.
- Telegram 401 `telegram_data_expired` → `canRetry: false`; 401
  `invalid_telegram_data`, 503, network error → `canRetry: true`.
- No initData, stored token valid → `signed-in`/`dev`; stored token 401 →
  removed, `needs-dev-login`; nothing stored → `needs-dev-login` with no
  request made.
- `devLogin` success stores the token; 404 → `dev-login-disabled`; 422 →
  `error` with the message.
- `logout` clears storage when the request succeeds and when it fails.
- A malformed success body → treated as a failure, not a crash.
- `make check` runs the Vitest suite.

**Notes:** spec §4 (token storage), §5.6. Dev uses `sessionStorage` (wired in
ticket 11), so tests use an in-memory fake.

---

## 11. Sign-in screen

Jira: TROP-24 · Type: Story · Depends on: 10 · Run via `/work-ticket`

**Goal:** open the page, sign in as alice, see "Logged in as alice"; open a
second tab as bob.

**Scope**
- `index.html`: Telegram WebApp script
  (`https://telegram.org/js/telegram-web-app.js`) before `main.ts`; an
  `#auth` container below the existing `#status` line.
- `frontend/src/auth-view.ts`: renders each state from ticket 10 into
  `#auth`, all user text via `textContent`:
  - `needs-dev-login`: name input + "Sign in" button; on
    `dev-login-disabled` shows "Dev login is disabled"; on `error` shows the
    message under the form.
  - `signed-in`: "Logged in as <name>"; a "Log out" button **only in dev
    mode** (logs out, shows the form).
  - `telegram-failed`: "Couldn't sign in with Telegram" + "Retry" button
    (re-runs `startAuth`) when `canRetry`; otherwise "Close and reopen the
    app" and no button. Never shows the dev form.
- `main.ts`: build `AuthEnv` from `window.fetch`, `sessionStorage`,
  `window.Telegram?.WebApp?.initData ?? ""` (minimal typed declaration for
  `window.Telegram`), then `startAuth` and render. `/health` line unchanged.

**Out of scope:** game UI; Telegram theming; BotFather/tunnel.

**Acceptance criteria** (manual, recorded in the PR with what was done)
- With `make dev`: sign in as `alice` → "Logged in as alice"; reload →
  still alice; second tab sign in as `bob` → bob there, alice still in the
  first tab.
- Log out → form again; reload → form.
- Name `<b>x</b>` is displayed literally, not as bold.
- API started without `TROPA_DEV_LOGIN` → "Dev login is disabled".
- Fake, badly signed `initData` → "Couldn't sign in with Telegram" + Retry,
  no dev form. The Telegram SDK reads launch data from the URL hash, so open
  `http://127.0.0.1:5173/#tgWebAppData=user%3D%257B%2522id%2522%253A1%257D%26auth_date%3D1%26hash%3Dbad`
  (if the SDK version ignores it, record in the PR how it was faked
  instead; no test hooks are committed).
- `make check` passes (eslint, tsc, Vitest).

**Notes:** spec §5.6.
