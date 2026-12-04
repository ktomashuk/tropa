---
name: work-ticket
description: Run the per-ticket loop for one Tropa Jira ticket - read and check the ticket, branch, implement (implementer agent), review (reviewer agent, at most 2 fix rounds), run checks, push, open the PR and move the ticket to In Review. Invoked by a human as `/work-ticket TROP-<n>` (add `--dry-run` to stop after the branch name is proposed, with no writes).
argument-hint: TROP-<n> [--dry-run]
disable-model-invocation: true
---

# /work-ticket

Arguments: `$ARGUMENTS`: a ticket key `TROP-<n>`, optionally followed by
`--dry-run`.

`docs/workflow.md` is the source of truth for this process; this skill only
automates it. If the two disagree, follow `docs/workflow.md` and tell the
human about the mismatch. Read `AGENTS.md` and `docs/workflow.md` before you
start.

You run in the main session and orchestrate: the `implementer` and `reviewer`
agents do the coding and the reviewing (subagents can't start other
subagents, so dispatching stays here). Do not use general-purpose plugin flows
(worktrees, branch-finishing, plugin review skills) while running this.

**Jira:** Atlassian MCP, `cloudId` `kirilltomashchuk.atlassian.net`. Move
tickets with `transitionJiraIssue` using the transition name (`In Progress`,
`In Review`, `Done`). If that transition isn't available from the ticket's
current status, stop and report. Comments you write on Jira start with
`[agent]`.

**Identity:** agents act under a bot identity, never a human account
(`docs/workflow.md`, Roles). Before any write to git or GitHub, check
`git var GIT_AUTHOR_IDENT`, `git var GIT_COMMITTER_IDENT` and
`gh api user --jq .login`. If any of them is not a bot identity (for the owner
it is `ktomashuk-bot`), stop and ask: the bot setup in
`.claude/settings.local.json` is probably missing.

**Ticket links:** where `docs/workflow.md` says "link the ticket", reference
it by key (`TROP-<n>`). Don't put Jira URLs in the repo or in PRs: the repo is
public.

**Dry run:** with `--dry-run`, do steps 1–2 but make **no writes at all**: no
Jira transitions or comments, no branch, no switch. (`git fetch origin` is
fine: it only updates remote-tracking refs.) Instead print
what you would have done (each transition, the branch name) and stop after
step 2 with a short report. Where a real run would stop (open dependency,
ambiguity, wrong status), report it as a blocker and carry on, so the report
covers all of steps 1–2.

## 1. Read and check the ticket

1. Read the ticket with `getJiraIssue`. Show the human its key, summary,
   status, goal, scope, out of scope and acceptance criteria.
2. Stop if the ticket is not in **Backlog**, or **In Progress** with no branch
   for it yet (check local and remote: `git fetch origin`, then
   `git branch -a --list '*TROP-<n>-*'`). Say what state it is in and ask how
   to proceed.
3. **Dependencies:** collect every ticket this one depends on: each `TROP-<n>`
   in the Notes' "Depends on" wording (with or without a colon), plus Jira
   "is blocked by" links (`getJiraIssue` with `view: "evidence"`). If the
   wording is unclear, list the candidates in the confirmation (item 5). For
   each one:
   - **Done** → fine.
   - Not Done → look for its merged PR:
     `gh pr list --state merged --search "TROP-<n> in:title" --json number,title,baseRefName,mergedAt`.
     It counts only if the title starts exactly with `TROP-<n>:` (so `TROP-1`
     doesn't match `TROP-10`) and `baseRefName` is `main`. If so, plan to move
     that ticket to **Done** (workflow lets an agent do this once the PR is
     merged); the move happens in item 6, after the go-ahead. Otherwise the
     dependency is open: **stop** and report which ticket blocks this one and
     its status.
4. **Ambiguity check:** read the ticket against `docs/` and the code it
   touches. If scope or acceptance criteria are unclear, contradict the docs,
   or the work clearly won't fit one PR (about 400 changed lines, excluding
   lockfiles and generated migrations), stop and ask. Don't guess.
5. **Confirm with the human:** summarise your understanding in a few lines
   (what you'll build, how each acceptance criterion will be checked, anything
   you'd flag) and the proposed branch name from step 2. Wait for a clear
   go-ahead before any write.
6. Move merged dependencies (from item 3) to **Done**, then move this ticket
   to **In Progress** unless it is already there.

## 2. Branch

- Branch name: `TROP-<n>-<slug>`, where the slug is 2–4 lowercase words from
  the summary joined by `-` (e.g. `TROP-9-postgres-alembic`).
- The working tree must be clean (`git status --porcelain` empty). If not,
  stop and ask; never stash or discard the human's changes.
- `git fetch origin` then `git switch --no-track -c <branch> origin/main`.
  `--no-track` matters: without it the branch tracks `origin/main`.

## 3. Implement

Dispatch the `implementer` agent with:
- the full ticket text (goal, scope, out of scope, acceptance criteria, notes),
- the branch name and the ticket key for commit messages,
- the specs the ticket links to.

When it reports, read its report, then check its work yourself:
`git log origin/main..HEAD`, `git diff --stat origin/main...HEAD`. If it
raised a question only the human can answer, stop and ask before going on.

## 4. Review (at most 2 fix rounds)

1. Dispatch the `reviewer` agent with the full ticket text. It is read-only
   and diffs against `main`, so first make sure local `main` matches
   `origin/main` (`git fetch origin main:main` is fine when `main` is not
   checked out).
2. Judge each finding yourself: don't accept or reject findings blindly.
   Verify each one against the code and the ticket.
3. If there are findings worth fixing, dispatch the `implementer` with exactly
   those findings (quote them: file:line, what, why) and the ticket text. Then
   review again.
4. Stop after **2 fix rounds**: at most 3 reviewer runs (initial review plus
   one after each fix round). Anything still open or disputed goes into the
   PR body under *Review findings* / *Open questions*.

Keep a log of every finding and what happened to it; it goes into the PR.

## 5. Checks

Run `make check` yourself in the main session. It must pass. If it fails and
the fix is clear and in scope, send it to the `implementer` (this doesn't use
up a review round, but list the fix under *Review findings* in the PR so the
human sees code no agent reviewed); otherwise stop and report the failure
output to the human.

Also check: the diff stays within scope, commits are `TROP-<n>: <imperative
summary>`, and size is about 400 changed lines or less (lockfiles and generated
migrations excluded). If it's over, stop and ask whether to split.

## 6. Push, PR, Jira

1. Push the branch by name: `git push -u origin <branch>`. Never push `main`,
   never force-push.
2. Open the PR: `gh pr create --base main --title "TROP-<n>: <summary>"
   --body-file <file>`. Write the body file outside the repo (a temp dir or
   the session scratchpad) so the working tree stays clean. The body follows
   `.github/pull_request_template.md` with every section filled:
   - **What & why:** the ticket key (no Jira URL) and what changed.
   - **How to verify:** commands and expected results, one per acceptance
     criterion.
   - **Notable decisions:** trade-offs, deviations from the ticket and why.
   - **Review findings:** the log from step 4.
   - **Open questions:** anything unresolved, or "None".
3. Comment on the ticket: `[agent] PR: <url>`.
4. Move the ticket to **In Review**.

## 7. Stop

Report to the human: the PR URL, the acceptance criteria and how each is
met, the review rounds, and any open questions. Then stop and wait. Never
approve, merge, or start the next ticket on your own.
