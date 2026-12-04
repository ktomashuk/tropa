---
name: plan-to-jira
description: Turn an approved Tropa plan in docs/plans/ into a Jira epic and tickets - parse the plan's ticket sections, show the list for approval, create the epic, tickets and "is blocked by" links, and write each key back into the plan. Skips anything that already has a key, so re-runs create nothing. Invoked by a human as `/plan-to-jira docs/plans/<file>.md` (add `--dry-run` to only parse and show the list).
argument-hint: docs/plans/<file>.md [--dry-run]
disable-model-invocation: true
---

# /plan-to-jira

Arguments: `$ARGUMENTS`: a plan path (`docs/plans/YYYY-MM-DD-<topic>.md`),
optionally followed by `--dry-run`.

`docs/workflow.md` ("From plan to tickets", "Ticket template") is the source
of truth; this skill only automates it. If the two disagree, follow
`docs/workflow.md` and tell the human. Read `AGENTS.md` and
`docs/workflow.md` before you start. Creating or editing the plan's content
is out of scope: this skill only adds keys to it.

**Jira:** Atlassian MCP, `cloudId` `kirilltomashchuk.atlassian.net`, project
`TROP`. Create issues with `createJiraIssue` (`cloudId`, `projectKey: "TROP"`,
`issueType`, `summary`, `description` in markdown, `parent` = epic key for
tickets). Read issues with `getJiraIssue`; `view: "evidence"` includes
`fields.issuelinks`. Create links with `executeWrite({ name:
"createJiraIssueLink", cloudId, inputs: { linkType: "Blocks", inwardIssue,
outwardIssue } })`.

**Identity:** this skill writes only to Jira (through the Atlassian MCP
connection, as the other skills do) and to the plan file. It never commits,
branches, pushes or touches GitHub, so no git identity is involved.

**No Jira URLs** in the plan or in ticket descriptions: the repo is public.
Keys only (`TROP-<n>`).

**Dry run:** with `--dry-run`, do steps 1–2 (Jira reads are fine) and print
the table from step 3, then stop. **No writes at all**: nothing in Jira, no
change to the plan file. Where a real run would stop and ask, report it as a
blocker and carry on, so the report is complete.

## 1. Parse the plan

Ignore anything inside fenced code blocks (```` ``` ````) while parsing.

**Header** (everything before the first `## <n>.` heading):
- `Status:` line: if present and not `approved…`, stop and ask
  (`docs/workflow.md`: tickets come only from an approved plan).
- `Epic: <name>` line, required. `Epic: <name> (Jira: TROP-<n>)` means the
  epic exists: reuse it. No `Epic:` line: stop and ask.
- Default ticket type: a line `Type: <Task|Story|Bug>`. Also accept clear
  prose that names one type for every ticket (e.g. "Every ticket type below
  is **Task**"). Anything vaguer is not a default.

**Ticket sections:** each `## <n>. <title>` heading starts a ticket; it ends
at a `---` line, the next `##` heading or the end of the file. Other `##`
headings are not
tickets. Section numbers must be unique.
- **Metadata line:** the first non-blank line after the heading, items
  separated by ` · `. Known items:
  - `Jira: TROP-<n>`: the ticket exists; the section is **keyed**.
  - `Type: <Task|Story|Bug>`: wins over the plan default.
  - `Depends on: <list>`: comma-separated plan section numbers (`3` means
    `## 3.`) and/or Jira keys (`TROP-9`); `—` (or `-`) means none.
  Any other item (e.g. ``Run via `/work-ticket` ``) is kept as is and goes
  into the ticket's Notes.
- **Body:** the ticket-template parts as bold labels: **Goal**, **Scope**,
  **Out of scope**, **Acceptance criteria**, optional **Notes**.
- **Summary** in Jira = the title, with markdown backticks removed.

Stop and ask, listing every problem at once, when: a `##` heading looks like
a ticket but doesn't match `## <n>. <title>`; a section has no metadata line
or no `Depends on:`; an **unkeyed** section has no type (neither its own nor
a plan default; never guess) or is missing Goal, Scope, Out of scope or
Acceptance criteria; a dependency names a section number that doesn't exist
or a key that isn't `TROP-<n>`; the dependencies between sections form a
cycle. Keyed sections only need a valid metadata line: their type and body
are not used.

## 2. Check against Jira (read only)

1. **Existing keys:** `getJiraIssue` (`view: "evidence"`) for the epic key
   and every keyed section. Stop and ask if a key doesn't exist, isn't in
   `TROP`, the epic key isn't an Epic, or a ticket's summary clearly doesn't
   match its section title.
2. **Dependency keys** that aren't in the plan: `getJiraIssue` each; stop
   and ask if one doesn't exist.
3. **Resolve dependencies:** map each section number to that section's key
   (or to "new <n>" if it will be created in this run).
4. **Links on keyed sections:** from the `issuelinks` already read, note any
   dependency with no "is blocked by" link on the keyed ticket. These are
   **missing links** (e.g. a run that stopped between creating a ticket and
   linking it). They are reported, not created by default.

**Link idempotency:** links are created only for tickets created in this
run, right after each ticket. Keyed tickets get no new links unless the
human asks for the missing ones in step 3.

## 3. Show the list and wait for approval

Show:
- **Epic:** "reuse TROP-<n> (<name>)" or "create Epic '<name>'".
- A table: section, title, type, key (existing `TROP-<n>` or **new**),
  depends on (keys, or "new <n>").
- The links to create (`<ticket> is blocked by <dependency>`) and any
  **missing links** from step 2.

**Nothing to create** (epic keyed, every section keyed): say so, list any
missing links, and stop: no Jira writes, no change to the file. The only
exception is missing links the human explicitly asks you to create (step 4,
item 3). Re-running on a processed plan creates nothing.

Otherwise ask for a clear go-ahead (with `--dry-run`, stop here). Any change
the human wants to the tickets themselves goes into the plan first; then
start again from step 1.

## 4. Create, writing each key back immediately

Write each key into the plan file **right after** its issue is created,
before the next Jira call, so a run that stops halfway can be re-run without
duplicates.

1. **Epic** (if new): `createJiraIssue` with `issueType: "Epic"`, summary =
   the epic name, description = the plan's path and its goal/outcome
   paragraph if it has one. Write back: `Epic: <name>` becomes
   `Epic: <name> (Jira: TROP-<n>)`.
2. **Tickets**, unkeyed sections in dependency order (dependencies first;
   ties by section number): `createJiraIssue` with the type, summary,
   `parent` = epic key and this description (markdown, same shape as the
   section; TROP-11 is the model):

   ```
   **Goal:** <goal>

   **Scope**
   <scope bullets>

   **Out of scope:** <out of scope>

   **Acceptance criteria**
   <criteria bullets>

   **Notes:** Plan ticket <n>. Depends on: <keys, or "none">. <other metadata
   items>. <the section's own Notes, if any>
   ```

   Write back: prepend `Jira: TROP-<n> · ` to the section's metadata line
   (e.g. `Type: Story · Depends on: 3` becomes
   `Jira: TROP-14 · Type: Story · Depends on: 3`). Change nothing else.
3. **Links** for that ticket, right after the write-back: for each
   dependency, `createJiraIssueLink` with `linkType: "Blocks"`,
   `inwardIssue` = the dependency (the blocker), `outwardIssue` = the new
   ticket. **After the first link of the run**, read the new ticket back
   (`getJiraIssue`, `view: "evidence"`) and confirm it shows "is blocked by
   <dependency>". If the direction is reversed, stop and report; don't
   delete the link yourself. Approved missing links are created the same way.

If any call fails, stop and report what was created and written back so
far; the file is already consistent, so a re-run picks up from there.

## 5. Report and stop

Report: the epic key (created or reused), each section with its key and
whether it was created, the links created, anything skipped or left open.
Remind the human that the keyed plan goes into `main` through a normal docs
PR (`docs/workflow.md`, "From plan to tickets" step 4): this skill does not
commit, branch or open PRs. Then stop.
