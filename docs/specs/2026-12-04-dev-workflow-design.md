# Tropa — Development Workflow Design

Date: 2026-12-04
Status: approved (2026-12-04)

## 1. Intent

Agents write the code; humans read, approve and merge every change. The
workflow must make that cheap to do well:

- every change is a **small, single-purpose PR** tied to one Jira ticket;
- every contributor (the author now, collaborators later) gets the **same standards**,
  whatever agent tool they use, because the standards live in the repo;
- **nothing reaches `main` without the owner's approval** — enforced by
  GitHub (ruleset + CODEOWNERS). Agents additionally never approve or merge;
  that part is enforced by Claude Code permissions and convention, since a
  personal GitHub repo can't stop a write collaborator from pressing "merge"
  on an already-approved PR;
- the process is plain enough that a reviewer can follow what an agent did and
  why.

Product scope lives in `docs/specs/2026-12-04-tropa-mvp-design.md`; this
document covers only how work flows from idea to merged code.

## 2. Goals and non-goals

**Goals**

- Plan → Jira tickets → one PR per ticket → human review → merge → Done.
- Implementer and reviewer agents with separate contexts; the human is the
  final reviewer.
- Repo-level standards and quality gates (lint, types, architecture rules,
  tests) enforced locally and in CI.
- Agents act under a dedicated bot identity; humans under their own.

**Non-goals (for now)**

- Fully autonomous pickup of tickets (scheduled agents, GitHub App, CI-side
  agents). Every agent run is started by a human.
- Jira Automation rules (small quota on the Free plan).
- Release management, environments, deployment pipelines.

## 3. Constraints and existing setup

- **GitHub:** `ktomashuk/tropa`, public. Ruleset on `main` (active): no
  deletion, no force push, PR required with 1 approval, required status checks
  (list currently empty), admin bypass for the owner. Still to change (owner,
  in the GitHub UI, as part of Step 0): squash-only merges, require code owner
  review, require approval of the most recent push, and add the CI check once
  it exists.
- **Identities:** `ktomashuk` (owner, human reviewer/merger). `ktomashuk-bot`
  (write collaborator) is the identity agents use: commits, pushes, PRs.
  GitHub forbids approving your own PR, so a bot-authored PR always needs a
  human approval.
- **Jira:** site `kirilltomashchuk.atlassian.net`, project TROPA, key `TROP`,
  kanban. Types: Epic, Story, Task, Bug, Subtask. Statuses:
  `Backlog → In Progress → In Review → Changes Requested → Done`.
  Agents reach Jira through the Atlassian MCP connector; each contributor
  connects their own Atlassian account. Consequence (accepted): Jira
  transitions and comments made by an agent appear as the human whose
  connector it used; agent-written Jira comments start with `[agent]`.
- **Claude Code specifics:** subagents can't start other subagents, so
  orchestration runs in the main session (driven by a project skill), which
  dispatches the implementer and reviewer as subagents.

## 4. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | Own thin project skills + agents in `.claude/`, pointing at repo docs | Small, readable, versioned with the code; we write and maintain them | **Chosen** |
| B | Rely on the `superpowers` plugin's generic skills (subagent-driven development etc.) | Ready-made and rich, but large, generic, not Jira-aware, and every contributor must install the same plugin version | Optional personal aid, not part of the repo's process |
| C | Automated pickup (GitHub App / Actions agents reacting to tickets & comments) | Less manual, but secrets in CI, harder to observe, premature before the local loop is proven | Later |

Why A: the process itself should be code the team can read and review in PRs,
like everything else.

## 5. Design

### 5.0 Bootstrapping (Step 0)

The workflow is built by the same process it describes, in small tickets
under a "Step 0" epic, before any game code:

- Until the `work-ticket` skill exists, the main Claude session runs the
  per-ticket loop (§5.4) by hand, following this document. Every Step 0
  ticket still gets its own branch, bot-authored PR and human approval.
- Pieces that need code (CI, hooks, `check` command, the content of
  `docs/architecture.md` and `docs/conventions.md`) arrive with the ticket that
  introduces the code they describe — docs start as short stubs and grow.
- The CI job is named `ci`. Once the first CI PR is merged, the owner adds
  `ci` as a required status check in the ruleset.

### 5.1 Repository standards (tool-agnostic)

| File | Purpose |
|---|---|
| `AGENTS.md` | Canonical guide for any agent: how to set up, run, test, branch, commit, open PRs; links to the docs below |
| `CLAUDE.md` | One line importing `AGENTS.md` (`@AGENTS.md`) plus Claude-specific notes only |
| `docs/architecture.md` | Layers, dependency rule, where code goes, key mechanics |
| `docs/conventions.md` | Code style, naming, error handling, testing rules |
| `docs/workflow.md` | The human-readable version of this process: ticket lifecycle, PR rules, review |
| `.github/pull_request_template.md` | PR body skeleton (below) |

Standards are written once in these files; agent prompts reference them
rather than repeating them.

**Tool-agnostic split:** `docs/workflow.md` fully specifies the lifecycle any
contributor must follow (statuses, branch and PR naming, ticket template, PR
body, review rules), so someone using another agent tool can follow it by hand.
The Claude skills automate that procedure; they don't define it.

### 5.2 Claude Code layer (`.claude/`, committed)

- `settings.json` — shared permissions (allow the project's test/lint
  commands, `gh` read commands; deny pushes to `main` and merges), and hooks
  (format/lint the edited file after Write/Edit).
- `agents/implementer.md` — implements one ticket test-first within the
  ticket's scope; runs all checks before reporting; reports what changed and
  any doubts. Never pushes, never touches Jira.
- `agents/reviewer.md` — fresh-context review of the branch diff against the
  ticket's acceptance criteria and `docs/`: correctness, scope creep, missing
  tests, architecture violations. Returns findings ranked by severity; changes
  nothing.
- `skills/plan-to-jira/` — turns an approved plan in `docs/plans/` into an
  epic + tickets in `TROP`, after showing the list to the human for approval.
- `skills/work-ticket/` — the per-ticket orchestration (§5.4).
- `skills/address-review/` — handles human PR comments (§5.5).
- **Other plugins:** contributors may have general-purpose plugins installed
  (e.g. superpowers). They stay enabled for design and brainstorming, but
  `CLAUDE.md` states that for ticket work the repo's skills and this process
  take precedence (no plugin-driven worktrees, branch-finishing or review
  flows inside `/work-ticket`).

### 5.3 Tickets

- **Epic** per milestone; **Story** for a user-visible vertical slice;
  **Task** for technical work (setup, tooling, refactor); **Bug** for defects.
- One ticket = one PR. If a ticket turns out too big, split it in Jira before
  coding.
- Every ticket description follows one template:

  ```
  Goal: one sentence, the why.
  Scope: what to build (bullets).
  Out of scope: what not to touch.
  Acceptance criteria: checkable statements (each maps to a test or a manual check).
  Notes: links to spec sections, dependencies on other tickets.
  ```
- Tickets are created only from an approved plan, and the human approves the
  ticket list before it's created.

**Plans** (`docs/plans/YYYY-MM-DD-<topic>.md`) are written collaboratively by
the human and an agent. A plan has one section per ticket, already in the
ticket-template shape, plus its type and dependencies. "Approved" means the
human approved it in the session. `plan-to-jira` creates the tickets, writes
each Jira key back into its section (`Jira: TROP-n`), and skips sections that
already have a key, so re-runs don't duplicate. The plan, with keys, is then
committed through a normal docs PR.

### 5.4 Per-ticket loop (`/work-ticket TROP-n`)

1. Read the ticket; confirm with the human that it's unambiguous and its
   dependencies are Done. Move it to **In Progress**.
2. Create branch `TROP-n-short-slug` from up-to-date `main`.
3. Dispatch **implementer** with the ticket text and pointers to `docs/`.
4. Dispatch **reviewer** on the resulting diff. Implementer fixes findings;
   at most 2 review rounds, then remaining disagreements go to the human in
   the PR description.
5. Run all checks locally; they must pass.
6. Push as the bot; open PR titled `TROP-n: <summary>` using the template.
   Move ticket to **In Review** and add the PR link as a Jira comment.
7. Stop. The human reviews.

Commits: small, imperative messages prefixed with the key
(`TROP-n: add settle function`). PRs are squash-merged, so the PR title becomes
the commit on `main`.

**PR body template:** what & why (link ticket) · how to verify · notable
decisions and trade-offs · what the reviewer agent flagged and how it was
resolved · anything the author is unsure about.

**Size:** reviewable in one sitting; target ≲ 400 changed lines excluding
lockfiles and generated migrations. Bigger → split the ticket.

### 5.5 Human review and merge

- Human requests changes on GitHub → moves ticket to **Changes Requested**
  (or asks the agent to).
- `/address-review TROP-n`: reads unresolved PR comments, fixes each on the
  same branch (implementer), replies to each comment with what changed, pushes,
  moves ticket back to **In Review**.
- Human approves and squash-merges. The ticket moves to **Done** (human in the
  UI, or the agent at the start of the next `/work-ticket` when it sees the PR
  merged).
- **Who approves:** only `ktomashuk` for now, via `CODEOWNERS` (`* @ktomashuk`)
  + "require code owner review". So a bot approval never counts, and with
  "require approval of the most recent push" a bot push after approval needs
  re-approval. Revisit when collaborators contribute code.
- Agents never approve, merge, force-push or push to `main`. Force-push and
  direct pushes to `main` are blocked by the ruleset; approve/merge are denied
  in `settings.json` (`gh pr merge`, `gh pr review --approve`, merge via
  `gh api`) and forbidden in `AGENTS.md`.

### 5.6 Quality gates

- Local: pre-commit runs formatters/linters; `make check` (or equivalent) runs
  everything CI runs.
- CI (GitHub Actions) on every PR: lint, type check, architecture check, tests
  (with Postgres). The CI job is a **required status check** on `main`.
- Exact tools are defined in the product spec (§5.6) and `docs/conventions.md`.

## 6. Left to the builder

- Exact wording of agent prompts and skills.
- Hook commands and the exact permission allow/deny lists.
- Whether to use `make`, `just` or plain scripts for `check`.
- CI job layout and caching.
- Jira labels/components, if any.
- Exact plan file layout beyond the per-ticket sections.
