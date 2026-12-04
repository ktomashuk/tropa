# Architecture

Clean architecture, kept lean. Persistence (TROP-9) and the client (TROP-10)
sections are added by their tickets.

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
| `application` | One class or function per use case; orchestrates domain objects through interfaces (`typing.Protocol`) | `domain` |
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

## Application entry point

`tropa.presentation.app:create_app()` builds the FastAPI app (an app factory, so tests
get a fresh app each time). `make run` serves it with uvicorn.

## Key mechanics

Resource production uses lazy settlement (snapshot + rate, no server tick loop)
and row locking for spending. See `docs/specs/2026-12-04-tropa-mvp-design.md`
§5.1 (settlement) and §5.3 (unit of work, locking). This section will point to the code once it exists.
