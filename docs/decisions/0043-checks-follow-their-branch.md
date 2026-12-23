# ADR 0043: Post a check only while its commit is on a branch it was tested on

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0031](0031-webhook-intake.md), [ADR 0035](0035-advisory-check.md)

## Context

A check is posted to the commit its signed verdict names, and nowhere else (ADR 0035). If the branch is force-pushed
after the run that failed, the check still goes to the old commit. GitHub shows it on that commit only, so it never
reads as a result for the branch's new head. That is the "freeze publication against the old SHA" the blueprint asks
for, and it already holds.

What nothing does is notice. Between a red run and the owner's approval, a force-push can leave the commit on no branch
at all. A check posted then reports on a commit that no pull request shows, and that nobody will review. The threat
model listed this as not built. The blueprint asks that "a report on a stale SHA can't publish as current", and for a
fixture that simulates a force-push.

GitHub can tell whether a commit is still on a branch. Comparing `BRANCH...SHA` answers `identical` or `behind`, with
nothing ahead, when the commit is the branch's head or an ancestor of it. Any other answer means the commit has changes
the branch does not. This was checked on this repository on 2026-12-23. `7c63bee`, a commit that a rebase left off
`main`, compared as `diverged` (8 ahead). `1899bd2`, on `main`, compared as `behind` (74 behind, 0 ahead, no commits
listed). A branch whose name has a slash compares the same way, and a branch that does not exist answers 404.

## Decision

**`ow publish-check` posts a check only if, when asked, its commit is still on a branch it was tested on.**
Otherwise nothing is posted, and nothing is recorded: the command says which branch the commit has left, and exits
with status 1. The approval stays in force until it expires.

- **Which branches.** Each recorded delivery for the commit names a workflow run (ADR 0031). Its branch is the run's
  `head_branch`, read from GitHub with an `actions: read` token. The run must still name the delivery's commit, or
  nothing is posted. The commit must be on at least one of those branches.
- **A finding with no delivery.** A bundle from `ow capture` has no recorded delivery, so the owner names the branch
  with `--branch`. Where the ledger already names branches, `--branch` is refused: the runs, not the owner, say where
  the commit was tested.
- **On the branch.** The commit is on the branch when comparing `BRANCH...SHA` gives `identical` or `behind` with
  nothing ahead. `ahead` or `diverged` means it is not. The request uses a `contents: read` token.
- **A deleted branch.** If the branch is gone (404), the repository's default branch is compared instead. A branch
  deleted after merging still counts, through the commit it left on the default branch. A branch deleted without
  merging does not count.
- **Frozen to its commit.** A check is never moved to a branch's new head. A new head needs its own failed run,
  verdict and approval.
- **Order.** If an earlier attempt's answer was lost, the commit's checks are searched first, as before, and a check
  found there is recorded whatever the branch now holds: it was already posted. The branch is asked about just
  before the publication is recorded as dispatched. A force-push that lands between that question and the post
  is not noticed. That window is one request.
- **Bounds.** Branch names are checked before they enter a URL: letters, digits, `.`, `_`, `-`, `+` and `/`, at most
  255 characters, with no `..` or `//`, no `/` at either end, and no `-` or `.` at the start. Git allows more, and a
  branch it allows but this rule does not is not compared, so its check is not posted. A comparison answer is read up to 1 MiB, as every JSON
  answer is. A commit on its branch gives an empty diff. If GitHub refuses a request, or an answer is too large,
  nothing is posted.

## Alternatives considered

- **Post anyway, frozen to the old commit.** That is what happened before this decision, and it never reads as current.
  But it reports on a commit that no branch holds, so no one acts on it. Refusing is the stricter reading of the
  blueprint's rule, and a commit that comes back to a branch can still be published.
- **Subscribe to `push` events and record force-pushes.** A push event names only the branch's old head, not every
  commit the force-push dropped. A missed delivery would then hide a force-push. Asking GitHub at the moment of
  posting sees the branch as it is.
- **Compare with the default branch only.** A finding on a feature branch could then never be published before it
  merged.

## Consequences

- Publishing asks for two more tokens, and makes one or two requests per branch, plus one for the repository when a
  branch is gone.
- A bundle without a recorded delivery needs `--branch`.
- The milestone 6 demonstration ran before this decision, and its record stays as it ran.
