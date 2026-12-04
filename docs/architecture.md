# Architecture

_Stub. Filled in as the code arrives: layers in TROP-4, persistence in TROP-9._

Will cover:

- **Layers**: `domain`, `application`, `infrastructure`, `api` (clean
  architecture), what each holds, and the dependency rule that is enforced by
  a lint check.
- **Where code goes**: a short map from "I need to add X" to the folder.
- **Key mechanics**: lazy settlement of resource production (snapshot +
  rate), transactions and row locking. Source:
  `docs/specs/2026-12-04-tropa-mvp-design.md` §5.
- **Persistence**: database, migrations, test database.
- **Client**: how the frontend talks to the API.
