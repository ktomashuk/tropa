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

_Filled in by TROP-4 (backend) and later tickets (pre-commit, database, frontend)._

## Run

_Filled in by TROP-4._

## Test and check

_Filled in by TROP-4 and extended by later tickets. One command will run everything CI runs._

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
