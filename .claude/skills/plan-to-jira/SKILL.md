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
`fields.issuelinks`. Search with `searchJiraIssuesUsingJql` (`cloudId`,
`jql`). Create links with `executeWrite({ name:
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

Lines inside fenced code blocks (```` ``` ````) are never structure: not
headings, metadata lines, body labels or `Status:`/`Epic:`/`Type:` header
lines. A code block inside a section's body is still content: copy it into
the ticket description as is.

**Header** (everything before the first `## <n>.` heading):
- `Status:` line, required: if it is missing or not `approved…`, stop and
  ask (`docs/workflow.md`, "From plan to tickets" step 2: tickets come only
  from an approved plan).
- `Epic: <name>` line, required. `Epic: <name> (Jira: TROP-<n>)` means the
  epic exists: reuse it. No `Epic:` line: stop and ask.
- Default ticket type: a line `Type: <Task|Story|Bug>`. Also accept clear
  prose that names one type for every ticket (e.g. "Every ticket type below
  is **Task**"). Anything vaguer is not a default.

**Ticket sections:** a `##` heading whose text starts with a digit is a
ticket heading and must match `## <n>. <title>`; other `##` headings are not
tickets. A section ends at a `---` line, the next `##` heading or the end of
the file. Section numbers must be unique.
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

Stop and ask, listing every problem at once, when: a `##` heading starts
with a digit but doesn't match `## <n>. <title>`; two sections share a
number; a section has no metadata line or no `Depends on:`; an **unkeyed**
section has no type (neither its own nor a plan default; never guess) or is
missing Goal, Scope, Out of scope or Acceptance criteria; a dependency names
a section number that doesn't exist or a key that isn't `TROP-<n>`; a
`Type:` value (a section's or the plan default line) isn't exactly `Task`,
`Story` or `Bug`; a `Jira:` item (on a metadata line or in the `Epic:`
line's `(Jira: …)`) isn't `TROP-<n>` (e.g. `Jira: TBD`); the
dependencies between sections form a cycle; an unkeyed section's Notes
states a `Depends on` that disagrees with its metadata line (this skill
doesn't edit plan content: the human fixes the plan and re-runs). Keyed
sections only need a valid metadata line: their type and body are not used.

## 2. Check against Jira (read only)

1. **Existing keys:** `getJiraIssue` (`view: "evidence"`) for the epic key
   and every keyed section. Stop and ask if a key doesn't exist, isn't in
   `TROP`, the epic key isn't an Epic, a ticket's summary clearly doesn't
   match its section title, a keyed ticket's parent isn't the epic key, or
   the `Epic:` line is unkeyed while some sections are keyed.
2. **Dependency keys** that aren't in the plan: `getJiraIssue` each; stop
   and ask if one doesn't exist.
3. **Resolve dependencies:** map each section number to that section's key
   (or to "new <n>" if it will be created in this run).
4. **Links on keyed sections:** from the `issuelinks` already read, note any
   dependency with no "is blocked by" link on the keyed ticket. An existing
   one is an entry with `type.name == "Blocks"` and `inwardIssue.key` = the
   dependency (e.g. TROP-11 shows `inwardIssue: TROP-8`, `type.inward: "is
   blocked by"`). The rest are **missing links** (e.g. a run that stopped
   between creating a ticket and linking it), including a dependency on a
   "new <n>" section: the human adds that link after this run.

**Links:** this skill creates links only for tickets it creates in this run,
right after each ticket. It never creates missing links on keyed tickets:
it reports them for the human to add by hand.

## 3. Show the list and wait for approval

Show:
- **Epic:** "reuse TROP-<n> (<name>)" or "create Epic '<name>'".
- A table: section, title, type, key (existing `TROP-<n>` or **new**),
  depends on (keys, or "new <n>").
- The links to create (`<ticket> is blocked by <dependency>`) and any
  **missing links** from step 2 (reported only: the human adds them).

**Nothing to create** (epic keyed, every section keyed): say so, list any
missing links, and stop: no Jira writes, no change to the file, whatever the
human answers. Re-running on a processed plan creates nothing.

Otherwise ask for a clear go-ahead (with `--dry-run`, stop here). Any change
the human wants to the tickets themselves goes into the plan first; then
start again from step 1.

## 4. Create, writing each key back immediately

Write each key into the plan file **right after** its issue is created,
before the next Jira call. That keeps the window between "created in Jira"
and "keyed in the plan" small; the pre-create search covers the rest (a
session that died, a call that timed out after creating, a failed edit).

**Before each create**, search Jira (`searchJiraIssuesUsingJql`): for
the epic `project = TROP AND issuetype = Epic AND summary ~ "<name>"`, for a
ticket `project = TROP AND parent = <epic key> AND summary ~ "<summary>"`
(escape `\` and `"` in the name or summary as `\\` and `\"`). If a hit's
summary matches exactly, stop and ask whether to adopt that key (write it
back, no create; an adopted ticket counts as keyed, so its missing links are
reported, not created). If the human declines, stop; create only if they
explicitly say to create a new issue anyway. If a create call errors or
times out, don't retry blindly: run the same search, and also list recent
issues without text search (`summary ~` is fuzzy and the index may lag a
just-created issue): `project = TROP AND parent = <epic key> AND created >=
-15m ORDER BY created DESC` for a ticket, `project = TROP AND issuetype =
Epic AND created >= -15m ORDER BY created DESC` for the epic, and compare
summaries exactly yourself; an exact match is handled as above. Jira can
still lag, so if nothing matches, stop and ask the human to check Jira
before retrying; never retry automatically.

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

   If the section's own Notes already states `Depends on`, don't repeat it
   (step 1 checked that it agrees with the metadata line).

   Write back: prepend `Jira: TROP-<n> · ` to the section's metadata line
   (e.g. `Type: Story · Depends on: 3` becomes
   `Jira: TROP-14 · Type: Story · Depends on: 3`). Change nothing else.
3. **Links** for that ticket, right after the write-back: for each
   dependency, `createJiraIssueLink` with `linkType: "Blocks"`,
   `inwardIssue` = the dependency (the blocker), `outwardIssue` = the new
   ticket. **After the first link of the run**, read the new ticket back
   (`getJiraIssue`, `view: "evidence"`) and confirm it has the "is blocked
   by" entry described in step 2, item 4. If the direction is reversed,
   stop and report; don't delete the link yourself.

If any call fails, stop and report what was created and written back so
far. A re-run picks up from there; its pre-create search catches an issue
that was created but never keyed.

## 5. Report and stop

Report: the epic key (created or reused), each section with its key and
whether it was created, the links created, anything skipped or left open.
Remind the human that the keyed plan goes into `main` through a normal docs
PR (`docs/workflow.md`, "From plan to tickets" step 4): this skill does not
commit, branch or open PRs. Then stop.
