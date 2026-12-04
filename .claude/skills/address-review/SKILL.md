---
name: address-review
description: Address the owner's review comments on a Tropa ticket's open PR - collect every unaddressed comment, fix what should be fixed (implementer agent) on the same branch, run checks, push, reply to each comment, and move the ticket back to In Review. Never resolves threads. Invoked by a human as `/address-review TROP-<n>`.
argument-hint: TROP-<n>
disable-model-invocation: true
---

# /address-review

Argument: `$ARGUMENTS`, a ticket key `TROP-<n>`.

`docs/workflow.md` ("Review and merge") is the source of truth; this skill
only automates it. If the two disagree, follow `docs/workflow.md` and tell
the human. Read `AGENTS.md` and `docs/workflow.md` before you start.

You run in the main session: you judge the comments, the `implementer` agent
makes the code changes. Do not use general-purpose plugin flows (worktrees,
branch-finishing, plugin review skills) while running this.

**The goal is that no comment gets lost.** Every comment you collect in
step 2 ends with a reply: what changed, or why not.

**Identity:** agents act under a bot identity, never a human account. Before
any write to git or GitHub, check `git var GIT_AUTHOR_IDENT`,
`git var GIT_COMMITTER_IDENT` and `gh api user --jq .login`. If any of them
is not a bot identity (for the owner it is `ktomashuk-bot`), stop and ask.
Below, `<bot>` is that login.

**Jira:** Atlassian MCP, `cloudId` `kirilltomashchuk.atlassian.net`; move
tickets with `transitionJiraIssue` and the transition name. Jira comments
start with `[agent]`. Refer to tickets by key only on GitHub; no Jira URLs
(the repo is public).

## 1. Find the PR and its branch

1. Find the open PR by the ticket key:
   `gh pr list --state open --search "TROP-<n> in:title" --json number,title,headRefName,baseRefName,isCrossRepository,url`.
   Keep only a PR whose title starts exactly with `TROP-<n>:` (so `TROP-1`
   doesn't match `TROP-10`) and whose base is `main`. None, more than one, or
   a PR from a fork (`isCrossRepository`): stop and ask.
2. Its `headRefName` is the branch. The working tree must be clean
   (`git status --porcelain` empty); if not, stop and ask, never stash or
   discard the human's changes.
3. `git fetch origin`, then get onto the branch at the remote's tip:
   - local branch exists: `git switch <branch>`, then
     `git merge --ff-only origin/<branch>`. If that fails the local branch
     has diverged: stop and ask.
   - otherwise: `git switch -c <branch> origin/<branch>`.

   Then `git rev-list origin/<branch>..<branch>` must be empty. If it isn't,
   there are local commits nobody pushed or reviewed (an earlier run that
   stopped?): stop and ask.

## 2. Collect unaddressed comments

Read everything on the PR in one query (replace `<n>` with the PR number):

```sh
gh api graphql -F owner=ktomashuk -F repo=tropa -F pr=<n> -f query='
query($owner:String!,$repo:String!,$pr:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$pr){
  reviewThreads(first:100){totalCount nodes{id isResolved isOutdated path line originalLine
    comments(first:100){totalCount nodes{databaseId author{login} body url}}}}
  reviews(first:100){totalCount nodes{databaseId author{login} state body url}}
  comments(first:100){totalCount nodes{databaseId author{login} body url}}}}}'
```

If any `totalCount` is above 100, some items weren't fetched: say so and
stop rather than miss comments.

Unaddressed comments come in three kinds:

| Kind | Unaddressed when | Reply goes |
|---|---|---|
| Inline review thread | `isResolved` is false and the thread's **last** comment is not by `<bot>` (if the bot spoke last, it is waiting on the owner) | in the thread |
| Review summary (the body of a review) | body is not empty, author is not `<bot>`, and its `databaseId` is not listed in any bot summary comment (below) | the summary comment |
| PR conversation comment | author is not `<bot>`, and its `databaseId` is not listed in any bot summary comment | the summary comment |

A **summary comment** is a PR conversation comment by `<bot>` whose first
line is a marker listing the IDs it answered, `R` for review summaries and
`C` for conversation comments:
`<!-- address-review: R3567890123 C2845678901 -->`. It's posted in step 6.
Matching by ID, not time, means a comment posted while a run is in progress
is still picked up by the next run. Known gap: an edit to a comment that
was already answered is not detected; the owner should post a new comment
instead.

For an unaddressed thread, what the owner asks is **every comment after the
bot's last reply** in it (all of them if the bot hasn't replied), not just
the last one. The reply goes to the thread's first comment.

Outdated threads (`isOutdated`) still count; read them against the current
code. Their `line` is null: use `originalLine` as the location.

Nothing unaddressed: tell the human and stop.

## 3. Decide, then confirm with the human

For each comment, read the code it points at and the ticket
(`getJiraIssue`), then decide:

- **fix:** it's right and within the ticket's scope;
- **no change:** it's wrong for this code, or already handled (e.g. the
  owner already committed a GitHub suggestion); explain why with evidence
  (code, docs, a test, the commit). Don't agree just to agree, and don't
  refuse just to avoid work;
- **new ticket:** it's right but outside the ticket's scope (`AGENTS.md`:
  anything else becomes a new ticket); propose the ticket instead of
  doing the work;
- **question:** it's unclear what the owner wants.

Show the human a numbered list: each comment (author, where, a short quote),
your decision and a one-line plan. Ask about every **question** item and
whether to create each proposed **new ticket**. Wait for a clear go-ahead
before changing anything. Create the approved tickets now (Jira, in the
ticket template from `docs/workflow.md`), so replies can name their keys.

## 4. Fix

No **fix** items (all no change, new ticket or question): skip steps 4–5
and go to step 6.

Dispatch the `implementer` agent with:
- the ticket text and the branch name;
- exactly the **fix** comments, each quoted with its location (path:line)
  and URL, plus what you decided to do about it.

It commits on the branch (`TROP-<n>: <summary>`). Then check its work
yourself (`git log origin/<branch>..HEAD`, `git diff origin/<branch>...HEAD`)
against each comment: does the change really answer it? If not, send it back
once with what's missing; still not right, mark that comment
**not done** and say why in the reply.

## 5. Check and push

1. `make check` must pass. If it fails and the fix is clear, send it to the
   `implementer` and run `make check` again; repeat until green, or stop and
   report the failure to the human.
2. Push by name: `git push origin <branch>`. Never force-push; new commits
   only. If the push is rejected (someone pushed to the branch meanwhile,
   e.g. the owner committed a suggestion), run `git fetch origin` and stop
   and ask. Never rebase, pull-merge or force on your own.

## 6. Reply to every comment

Write each reply body to a file outside the repo (a temp dir or the session
scratchpad) and pass it with `-F body=@<file>`, so quotes and newlines survive.

- **Inline thread:** reply in the thread to its first comment:
  `gh api repos/ktomashuk/tropa/pulls/<n>/comments/<first-comment-databaseId>/replies -F body=@<file>`.
- **Review summaries and conversation comments:** one PR comment,
  `gh pr comment <n> --body-file <file>`. Its first line is the ID marker
  (step 2) listing exactly the comments it answers, then one entry per
  comment (link to it, short quote, reply). Skip it if there are no such
  comments.

Each reply says what changed and names the commit (short SHA), or why
nothing changed, or the new ticket's key (or "proposed, not created" if the
human declined). Never resolve threads; the owner resolves them.

## 7. Jira and stop

1. If the ticket is in **Changes Requested**, move it to **In Review**. If it
   is already in **In Review**, leave it there. Any other status, or the
   transition isn't available: report it and leave the ticket alone.
2. Report: each comment and what happened to it, the commits, `make check`
   result, new tickets, and anything left open. Then stop and wait. Never
   approve or merge.
