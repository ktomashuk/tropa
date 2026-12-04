# Tropa — MVP Design

Date: 2026-12-04
Status: approved (2026-12-04)

## 1. Intent and why

Tropa is a cooperative, session-based idle/management game — think multiplayer
Fallout Shelter. Players send workers to places (forest, mine, field); workers
produce resources over time, **including while nobody is online**. Up to 10
friends share one game/village and work toward a common goal. Target client:
a Telegram Mini App (web page inside Telegram, also usable on Telegram Desktop),
minimal graphics.

The project has two goals, in this order of importance for decisions:

1. **Prove the core loop works** before investing in game design: offline
   production, live-ticking counters, multiple players in one game, and safe
   concurrent spending of a shared pool. Avoid building everything and then
   discovering the foundation doesn't hold.
2. **Build it in small, reviewable steps.** Code is written by agents, but every
   change is read and understood by a human. The development workflow itself
   is specified separately from this document.

Game design is explicitly unfinished and will iterate. The MVP must be a
foundation that survives design changes, not a balanced game.

## 2. Goals, non-goals, anti-goals

### Goals (MVP)

- Sign in via Telegram Mini App; a dev-only login for local work and tests.
- Create a game, start it solo, invite others via code / Telegram deep link;
  late joiners enter the running game.
- Each player has 2 workers. Three places: forest → wood, mine → stone,
  field → grain. Assign a worker to a place, or recall it to idle.
- Production: **10 units per 5 seconds per worker** (constants, easily
  changed).
- Each worker's output goes to **both** the player's personal pool **and** the
  game's shared pool (placeholder rule, no balancing intended).
- Client shows personal and shared counters ticking live while open; on reopen
  the counters reflect everything produced while away.
- Players see the same shared state; other players' changes may appear with a
  delay (up to one poll interval).
- Dummy "spend N of resource X from the shared pool" buttons. Concurrent spends
  that together exceed the balance: exactly one succeeds, the other gets a clear
  "not enough wood" error. Never a negative balance, never a lost update.

### Non-goals (MVP)

- Real game design: buildings, upgrades, village level/XP, goals, balancing,
  storage caps, who-may-spend-shared rules (voting, roles).
- SSE / WebSockets (planned as the first post-MVP step).
- Push notifications, background jobs, scheduled events.
- Google or other auth providers (data model allows adding them later).
- Production deployment/hosting beyond what's needed to open the Mini App
  (a tunnel is fine for the MVP).
- Graphics, animations, polish.

### Anti-goals (failure even if it "works")

- Code that a reviewer can't read and explain.
- A server-side tick loop writing to the DB every tick.
- Client-authoritative state (client decides how much was produced).
- Over-engineered layering that makes a 3-button MVP feel like enterprise
  software.

## 3. Constraints

- Backend: Python 3.12, FastAPI, PostgreSQL. `uv` for dependency management.
- Local environment: WSL2 on Windows, with uv, Docker and Node available.
- Telegram Mini Apps require a public HTTPS URL; local dev needs a tunnel
  (cloudflared or ngrok).

## 4. Approaches considered

All approaches share: FastAPI + Postgres, lazy "snapshot + rate" production
model, row locking for spends.

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | JSON API + thin web client (Vite + plain TypeScript) + polling | Fewest moving parts; client is reused as-is for the Telegram Mini App; others' changes lag by one poll | **Chosen** |
| B | Same as A, plus SSE from day one (Postgres `LISTEN/NOTIFY`) | Live updates from others, but connection management/reconnects/fan-out get tangled with proving the core loop | Deferred — first post-MVP step |
| — | Server-side game loop ticking the DB | Intuitive, but writes scale with players × ticks, races with spends, awkward offline catch-up | Rejected |
| — | Server-rendered HTML (HTMX) | All-Python, but backend returns HTML; future Telegram/mobile clients want JSON | Rejected |

Auth: **Telegram `initData` chosen over Google OAuth** — no redirect flow, HMAC
check with the bot token, invites via deep link. Plus an env-gated dev login.

## 5. Decided design

### 5.1 Core mechanic: snapshot + rate (lazy settlement)

The server never ticks. Production accrues **continuously** and is stored as
fixed-point integers (milli-units) so partial progress is never lost or
over-credited. Each resource pool row stores:

```
amount_milli  bigint       -- settled amount at as_of, in 1/1000 units
as_of         timestamptz  -- instant the amount is valid at
rate_milli    bigint       -- milli-units per second (sum of contributing workers)
```

- Design constants: `YIELD_PER_WORKER = 10` units per `5s` → 2 units/s →
  `2000` milli-units/s per worker.
- **Settle(now):** `amount_milli += rate_milli * elapsed_ms / 1000` (integer
  math, floor), `as_of = now`. Assigning or recalling mid-way credits exactly
  what was produced at the old rate — no "assign at 4.9s, get a full tick"
  exploit, no lost progress on recall, and personal and shared pools stay
  consistent. (Chosen over whole-tick settlement, which mis-credits partial
  ticks on rate changes.)
- **Displayed / spendable amount** = `floor(amount_milli / 1000)`. Whether the
  client shows a smooth counter or steps of 10 every 5s is a presentation
  choice; the server model doesn't care.
- **Rate change** (assign/recall worker): within one transaction, lock the
  affected pool rows, settle each at `now`, then adjust `rate_milli`.
- A worker assignment affects **two** pool rows (personal + shared). Lock rows
  in a **deterministic order** (e.g. by primary key) to avoid deadlocks.
- **Read:** return `{amount, amount_milli, rate_milli, as_of, server_now}` — the
  client animates locally from these; the server is always authoritative.
- **Spend:** one transaction: `SELECT … FOR UPDATE` the pool row, settle, check
  `amount >= cost`, deduct or raise `InsufficientResources`.
- All time comes from the server clock (injected clock in domain code for
  testability).

### 5.2 Domain model (MVP)

Named `Game` (not "session") to avoid clashing with DB/auth sessions.

- **User** — internal id, display name. **AuthIdentity** — (provider,
  provider_user_id) → user. Providers: `telegram`, `dev`.
- **Game** — id, name, owner, invite code, created_at, `max_players = 10`.
  No lifecycle states in the MVP: a game is running from the moment it's
  created ("create" = "start solo"), never ends, and accepts joins until it has
  10 members. A user may be in several games; opening an invite for a game
  you're already in just opens that game. (Add a status field when real design
  needs lobby/end.)
- **Membership** — (game, user, joined_at). Joining (including creating) gives
  the player 2 idle workers and 3 personal pools.
- **Worker** — id, game, owner, `place` (`forest` | `mine` | `field` | null for
  idle).
- **ResourcePool** — (game, owner user or null for shared, resource) →
  amount/as_of/rate. Per game: 3 shared rows + 3 per player.

Places map 1:1 to resources for the MVP (forest→wood, mine→stone,
field→grain); keep this mapping in one place in the domain.

### 5.3 Architecture (clean architecture, lean)

```
backend/src/tropa/
  domain/          # entities, value objects, pure rules (settle, spend), errors
                   # no FastAPI, no SQLAlchemy imports
  application/     # use cases (AssignWorker, SpendShared, JoinGame…),
                   # repository/clock/unit-of-work interfaces
  infrastructure/  # SQLAlchemy models + repositories, Alembic, Telegram auth
  presentation/    # FastAPI routers, request/response schemas, DI wiring
frontend/          # Vite + TypeScript client
```

- Dependency rule: `presentation → application → domain`; `infrastructure` implements
  application interfaces. Enforced by a lint check (e.g. `import-linter`).
- Unit of work = one DB transaction per use case. Row locking lives in
  repository methods (e.g. `get_for_update`).
- Keep it lean: no CQRS, no event bus, no generic base repositories until a
  second real need appears.

### 5.4 API (REST, JSON)

Indicative, builder may refine names:

- `POST /auth/telegram` (body: initData) → session token
- `POST /auth/dev` (only when `TROPA_DEV_LOGIN=1`) → session token
- `POST /games` · `GET /games` (mine) · `POST /games/join` (invite code)
- `GET /games/{id}/state` → my workers, my pools, shared pools, members
- `POST /games/{id}/workers/{wid}/assign` (place or null)
- `POST /games/{id}/shared/spend` (resource, amount) → 200 or 409
  `insufficient_resources`

Errors use one consistent JSON error shape.

### 5.5 Client

- Vite + plain TypeScript, no UI framework, minimal CSS.
- Loads Telegram WebApp SDK; sends `initData` to `/auth/telegram`. Outside
  Telegram with dev login enabled, shows a "dev login" form.
- Polls `/state` every ~5s; animates counters between polls from rate/as_of
  using server-time offset.
- Own actions update the UI from the POST response immediately.
- Invite: shows code and `t.me/<bot>/<app>?startapp=<code>` link; app reads
  `start_param` on launch to auto-join.

### 5.6 Testing and code quality

- Domain: pure unit tests (settle math incl. partial progress, rate changes,
  spend rules) with a fake clock.
- Integration: real Postgres (Docker), Alembic migrations applied.
- **Concurrency test** (required): N parallel spend requests against one pool
  with balance for exactly one → exactly one success, rest 409, final balance
  correct.
- Telegram `initData` validation tested against known-good/forged payloads.
- TDD for domain and use cases.
- Checks: ruff (lint + format), mypy (strict on `domain`/`application`),
  import-linter, pytest; frontend: tsc + a linter.

### 5.7 Milestones (each roughly a handful of small vertical slices)

0. **Walking skeleton** — FastAPI `/health` + Postgres + Alembic + test infra;
   Vite client that calls `/health`.
1. **Auth** — users/identities; dev login; Telegram initData validation.
2. **Games** — create, list mine, join by code, members in state.
3. **Production** — workers, pools, settle, assign/recall, `GET /state`;
   client counters + buttons + polling.
4. **Shared spending** — spend endpoint, row locking, concurrency test, dummy
   buttons.
5. **Telegram end-to-end** — bot via BotFather, tunnel, Mini App launch, deep
   link invites. Playtest with friends.

Post-MVP candidates: SSE via `LISTEN/NOTIFY`; hosting; real game design.

## 6. Left to the builder

- Exact endpoint names, schema field names, error codes beyond those above.
- SQLAlchemy sync vs async (async preferred if it doesn't add friction).
- Session token format (signed opaque token vs JWT) and storage on client.
- testcontainers vs docker-compose for test Postgres.
- Frontend linter choice, CSS approach.
- Poll interval tuning.
