# A check withheld after a force-push, and posted once its commit was back

[ACTUAL RESULT, 2026-12-23] A finding was approved, and then a force-push left its commit on no branch. While the
commit was off its branch, `ow publish-check` posted nothing. Once the commit was back on the branch, the same approval
posted the same check ([ADR 0043](../../docs/decisions/0043-checks-follow-their-branch.md)). Every command ran once,
from a clean worktree at `847af96`. GitHub recorded that commit's push at 05:26:28Z, before the demonstration began.

**This shows the publication rule working on real GitHub, not how well OrderWitness diagnoses.** The failure is the
leak that milestone 6's demonstration wrote on purpose ([record](../github-app-demonstration/README.md)), brought back
on a branch made for this demonstration.

## Setup

- **The App and repository:** the same as in the [pull demonstration](../pull-intake/README.md#setup), with the
  webhook URL still at `https://example.invalid/webhook`. Deliveries come from the App's own log.
- **The ledger:** a copy of the pull demonstration's ledger, made with `ow backup` and `ow restore` at 05:27:40. It held
  two jobs that had ended, and the approval and check from milestone 6.
- **The branch:** [`force-push-demo`](https://github.com/professor3333/orderwitness-demo/tree/force-push-demo), made
  from `main` with one commit, `0e94978`, which brings the leak back. GitHub's own record of the branch's updates is
  in [branch-activity.json](branch-activity.json).

## What happened

| Time (UTC) | Step | Outcome |
|:--|:--|:--|
| 05:27:17 | Branch pushed with `0e94978`; the workflow started on it by hand | [run 51256345157](https://github.com/professor3333/orderwitness-demo/actions/runs/51256345157) failed at 05:27:39 |
| 05:28:05 | One `ow work --pull-secret-file` pass, 22 s | pulled 4 new deliveries and **recorded (202): run 51256345157 failed**; captured, snapshotted `0e94978` (14 files), and the fixed policy claimed `env:DEMO_GREETING_STYLE` in 5 replays ([log](work-1.log)) |
| 05:28:37 | `ow freeze`, then `ow-verifier verify`, 19 s | **mechanism supported**, all 15 arm outcomes as expected, seed 1551453644 ([log](verify.log), [verdict](verdict.json)) |
| 05:29:07 | `ow export`, `ow review … --decision accepted`, `ow approve-check` for 24 hours | check `eb991a5c…` approved ([log](approve.log), [bundle](bundle/)) |
| 05:29:18 | **Force-push** of `force-push-demo` back to `main`'s head, `a0f7274` | GitHub records a `force_push` from `0e94978` to `a0f7274` |
| 05:29:24 | `ow publish-check`, 4 s | **not published**, exit status 1: "commit 0e94978de518 is no longer on branch force-push-demo (GitHub compares it as ahead, 1 ahead)" ([log](publish-1.log)) |
| 05:30:02 | Push of `force-push-demo` back to `0e94978` | GitHub records a `push` from `a0f7274` to `0e94978` |
| 05:30:08 | `ow publish-check` again, same approval, 6 s | **posted**: "the commit is on branch force-push-demo"; [check run 158329018376](https://github.com/professor3333/orderwitness-demo/runs/158329018376), completed and neutral, on `0e94978` only ([log](publish-2.log), [check](check.json)) |
| 05:30:14 | `ow publish-check` a third time | `already published`, nothing asked of GitHub ([log](publish-3.log)) |

The refused attempt left no trace on GitHub or in the ledger. Before the second attempt, `0e94978` had no check named
OrderWitness. The ledger lists one publication for the check, made at 05:30:14 ([status.log](status.log)). The
approval made at 05:29:07 served both attempts. The check run's external ID is the approved digest. The branch was left
at `0e94978`, so the check stays visible there.

## What ADR 0043 said beforehand

The ADR was pushed with the code. It said that a commit no longer on any branch it was tested on gets nothing posted
and nothing recorded, with exit status 1, and that its approval stays in force. It also said that a commit back on its
branch can be published. Both held.

## What this does not show

- **The other paths, on real GitHub.** A deleted branch that counts through the default branch, a commit tested on
  several branches, and `--branch` for a finding without a delivery are covered by unit tests against a stand-in
  GitHub (`tests/unit/publish/test_publisher.py`), not here.
- **The race.** A force-push that lands between the branch question and the post is not noticed. That window is one
  request, and it was not exercised.
- **More than one repository.** The App is installed on the demo repository only.
