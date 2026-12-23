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
  constants `UPPER_CASE`. Use cases are `snake_case` verb phrases
  (`assign_worker`, `spend_shared`, `log_in_with_dev_name`); the full rules
  are in [Use cases](architecture.md#use-cases).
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
- **Tests:** Vitest (`npm test` in `frontend/`, or `make test-web`), in
  `<module>.test.ts` next to the module. Import `describe`, `it` and `expect`
  from `vitest`; globals are off. The rules under [Testing](#testing) apply,
  with `it.each` in place of `parametrize`. Keep decisions in modules without
  DOM access that take `fetch` and storage as arguments, so tests pass fakes
  (`src/auth.ts`).

## Testing

- **Test-first:** write the failing test, see it fail for the right reason,
  then implement.
- **Layout:** `backend/tests/` mirrors `src/tropa/` (`tests/presentation/`,
  `tests/domain/`, …); shared test helpers such as fakes live in
  `tests/tropa_testing/` and are imported as `tropa_testing.<module>`. Test
  files are `test_<module>.py`; test names say the behaviour:
  `test_spend_fails_when_balance_too_low`.
- **Shape:** arrange / act / assert, separated by blank lines; one behaviour per
  test, with inputs varied through `parametrize` (see below), not one function
  per input.
- **Test our behaviour, not the language or framework:** don't test that frozen
  dataclasses are equal and hashable, enums have values or Pydantic rejects
  wrong types. Counter-example: `test_display_name_is_equal_and_hashable_by_value`
  only checks what `@dataclass(frozen=True)` already guarantees.
- **Name the bug it catches:** before writing a test, ask "what realistic change
  to our code would make this fail?"; if there is none, don't write it.
  Do: `test_spend_fails_when_balance_too_low` (catches a missing balance check).
  Don't: a test that `AuthProvider.TELEGRAM == "telegram"` (a persisted value is
  pinned by a repository round-trip test, not by an enum test).
- **One case per rule or branch, plus boundaries:** cover each rule or branch
  once, and each limit just inside and just outside; more inputs through the
  same branch add review cost, not coverage. Example: the display name length
  limit is tested at 32 (accepted) and 33 (rejected), not also at 40, 100, ….
- **Same behaviour, different inputs: one table.** Use a single
  `pytest.mark.parametrize` with `ids`, not near-identical functions.
  Instead of ten `test_from_telegram_*` functions that each call
  `DisplayName.from_telegram(...)` and assert `.value`:

  ```python
  @pytest.mark.parametrize(
      ("first", "last", "username", "expected"),
      [
          ("Ann", "Lee", "ann_l", "Ann Lee"),
          ("  ", None, "  ann_l  ", "ann_l"),
          ("  ", "  ", "   ", "Player 42"),
          ("a" * 31 + " " + "b" * 8, None, None, "a" * 31),
      ],
      ids=["first-and-last", "username-fallback", "id-fallback", "truncation-strips-space"],
  )
  def test_from_telegram_picks_display_name(
      first: str, last: str | None, username: str | None, expected: str
  ) -> None:
      assert DisplayName.from_telegram(first, last, username, 42).value == expected
  ```

- **Depth follows risk:** contracts like "never raises", spending and
  concurrency (see **Concurrency** below), and auth get thorough coverage;
  plain data holders get none. Example: `DisplayName.from_telegram` promises
  never to raise, so every fallback and the truncation edge are covered;
  `ExternalIdentity` is a frozen dataclass with no logic and needs no test.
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
