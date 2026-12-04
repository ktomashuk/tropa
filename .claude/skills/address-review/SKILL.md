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
   `gh pr list --state open --search "TROP-<n> in:title" --json number,title,headRefName,baseRefName,url`.
   Keep only a PR whose title starts exactly with `TROP-<n>:` (so `TROP-1`
   doesn't match `TROP-10`) and whose base is `main`. None, or more than one:
   stop and ask.
2. Its `headRefName` is the branch. The working tree must be clean
   (`git status --porcelain` empty); if not, stop and ask, never stash or
   discard the human's changes.
3. `git fetch origin`, then get onto the branch at the remote's tip:
   - local branch exists: `git switch <branch>`, then
     `git merge --ff-only origin/<branch>`. If that fails the local branch
     has diverged: stop and ask.
   - otherwise: `git switch -c <branch> origin/<branch>`.

## 2. Collect unaddressed comments

Read everything on the PR in one query (replace `<n>` with the PR number):

```sh
gh api graphql -F owner=ktomashuk -F repo=tropa -F pr=<n> -f query='
query($owner:String!,$repo:String!,$pr:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$pr){
  reviewThreads(first:100){nodes{id isResolved isOutdated path line
    comments(first:50){nodes{databaseId author{login} body url createdAt}}}}
  reviews(first:100){nodes{databaseId author{login} state body url submittedAt}}
  comments(first:100){nodes{databaseId author{login} body url createdAt}}}}}'
```

Unaddressed comments come in three kinds:

| Kind | Unaddressed when | Reply goes |
|---|---|---|
| Inline review thread | `isResolved` is false and the thread's **last** comment is not by `<bot>` (if the bot spoke last, it is waiting on the owner) | in the thread |
| Review summary (the body of a review) | body is not empty, author is not `<bot>`, and it was submitted after the bot's last summary comment (below) | the summary comment |
| PR conversation comment | author is not `<bot>`, and it was created after the bot's last summary comment | the summary comment |

The **summary comment** is the PR comment the bot posts at the end of each
run (step 6); it starts with `<!-- address-review -->`. If there is none
yet, every non-bot review body and conversation comment counts.

Outdated threads (`isOutdated`) still count; read them against the current
code. If a query returns 100 items, there may be more: say so and stop
rather than miss comments.

Nothing unaddressed: tell the human and stop.

## 3. Decide, then confirm with the human

For each comment, read the code it points at and the ticket
(`getJiraIssue`), then decide:

- **fix:** it's right and within the ticket's scope;
- **no change:** it's wrong for this code, or already handled; explain why
  with evidence (code, docs, a test). Don't agree just to agree, and don't
  refuse just to avoid work;
- **new ticket:** it's right but outside the ticket's scope (`AGENTS.md`:
  anything else becomes a new ticket); propose the ticket instead of
  doing the work;
- **question:** it's unclear what the owner wants.

Show the human a numbered list: each comment (author, where, a short quote),
your decision and a one-line plan. Ask about every **question** item. Wait for
a clear go-ahead before changing anything.

## 4. Fix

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
   `implementer`; otherwise stop and report the failure to the human.
2. Push by name: `git push origin <branch>`. Never force-push; new commits
   only.

## 6. Reply to every comment

Write each reply body to a file outside the repo (a temp dir or the session
scratchpad) and pass it with `-F body=@<file>`, so quotes and newlines survive.

- **Inline thread:** reply in the thread to its first comment:
  `gh api repos/ktomashuk/tropa/pulls/<n>/comments/<first-comment-databaseId>/replies -F body=@<file>`.
- **Review summaries and conversation comments:** one PR comment,
  `gh pr comment <n> --body-file <file>`, that starts with the
  `<!-- address-review -->` marker and has one entry per comment (link to it,
  short quote, reply).

Each reply says what changed and names the commit (short SHA), or why
nothing changed, or the proposed new ticket. Never resolve threads; the owner
resolves them.

## 7. Jira and stop

1. If the ticket is in **Changes Requested**, move it to **In Review**. If it
   is already in **In Review**, leave it there.
2. For any **new ticket** proposals, list them for the human; create them
   only if the human says so.
3. Report: each comment and what happened to it, the commits, `make check`
   result, and anything left open. Then stop and wait. Never approve or
   merge.
