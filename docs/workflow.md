# Workflow

How work goes from an idea to merged code. This is the source of truth for
every contributor, whatever tools they use; agent skills in `.claude/` only
automate it. Design rationale: `docs/specs/2026-12-04-dev-workflow-design.md`.

## Roles

| Who | Does |
|---|---|
| Owner (`ktomashuk`) | Approves plans, reviews and approves PRs, merges |
| Contributor (human) | Plans with an agent, starts agent runs, reviews agent output |
| Agent | Implements and reviews code, opens PRs, updates Jira. Never approves or merges. |

Agents act under a bot GitHub identity (for the owner: `ktomashuk-bot`), never
under a human account, so GitHub always requires a human approval. New
contributors: ask the owner how to set up your agent's identity.

## From plan to tickets

1. A plan is written in `docs/plans/YYYY-MM-DD-<topic>.md`: one section per
   ticket, already in the ticket template below, plus type and dependencies.
2. The owner approves the plan.
3. Tickets are created in Jira project `TROP` (one epic per milestone), and
   each ticket's key is written back into its plan section as `Jira: TROP-<n>`.
4. The plan, with keys, is merged through a normal PR.

Plan format: the header has `Status: approved (<date>)`, `Epic: <name>` (and
optionally a default `Type: <Task|Story|Bug>`); each ticket is a
`## <n>. <title>` section, usually ending at `---` (or the next `##` heading
or end of file), whose first line is `[Type: <type> · ]Depends on: <section
numbers or TROP keys, or —>` (Type is optional when the header sets a
default; other ` · `-separated items, e.g. ``Run via `/work-ticket` ``, are
allowed and copied into Notes), then Goal, Scope, Out of scope, Acceptance
criteria and optional Notes. Once processed, the line starts with
`Jira: TROP-<n> · `. Details: `.claude/skills/plan-to-jira/SKILL.md`, which
automates step 3.

## Ticket template

```
Goal: one sentence, the why.
Scope: what to build (bullets).
Out of scope: what not to touch.
Acceptance criteria: checkable statements (each maps to a test or a manual check).
Notes: spec links, dependencies (Depends on: TROP-<n>).
```

Types: **Epic** (milestone), **Story** (user-visible slice), **Task**
(technical work), **Bug** (defect). One ticket = one PR; split tickets that
are too big before coding.

## Ticket lifecycle

```
Backlog → In Progress → In Review ⇄ Changes Requested → Done
```

| Status | Meaning | Who moves it there |
|---|---|---|
| Backlog | Planned, not started | (created here) |
| In Progress | Branch exists, work underway | Whoever starts the ticket |
| In Review | PR open and waiting for the owner | Agent/contributor, when the PR is opened or updated |
| Changes Requested | Owner asked for changes on the PR | Owner (or an agent, on the owner's request) |
| Done | PR merged | Owner, or an agent when it sees the PR merged |

Start a ticket only when all tickets it depends on are Done.

## Doing a ticket

1. Read the ticket. If anything is ambiguous, ask before starting.
2. Move it to **In Progress**.
3. Branch from up-to-date `main`: `TROP-<n>-<short-slug>`.
4. Implement test-first, within the ticket's scope only.
5. Self-review, then get an independent review (a fresh agent or a human) of
   the diff against the acceptance criteria and `docs/`. Fix findings; at most
   two rounds. Anything still disputed goes into the PR body.
6. Run all checks (see `AGENTS.md`); they must pass.
7. Commits are made as you go, each as `TROP-<n>: <imperative summary>`.
   Push the branch. Never force-push; fix mistakes with new commits.
8. Open a PR titled `TROP-<n>: <summary>` using the template; link the ticket.
9. Comment the PR link on the ticket (agents prefix comments with `[agent]`)
   and move it to **In Review**. Stop and wait.

## Review and merge

- The owner reviews on GitHub. To request changes, leave comments and move the
  ticket to **Changes Requested**.
- Addressing comments: fix each one on the same branch, reply to each comment
  with what changed (or why not), push, move the ticket back to **In Review**.
  The owner resolves threads.
- The owner approves and **squash-merges**; the PR title becomes the commit on
  `main`. The branch is deleted automatically.
- The ticket moves to **Done**.

## Rules GitHub enforces on `main`

Once the `main` ruleset is fully configured (owner steps after TROP-3 and
TROP-5):

- No direct pushes, no force-pushes, no deletion (the owner keeps an admin
  bypass for emergencies only).
- Every change arrives through a PR with an approval from a code owner
  (`.github/CODEOWNERS`); a push after approval needs re-approval.
- Required checks must pass (`ci`, from TROP-5 on).
- Squash merge is the only merge method.
