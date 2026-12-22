# The GitHub App on an owned repository

[ACTUAL RESULT, 2026-12-22] Milestone 6's demonstration: one GitHub App, installed on one repository its owner
controls, took a failed CI run from webhook delivery to a neutral, advisory check on the commit, through the commands
in the [App guide](../../docs/operations/github-app.md). Every step below ran once, at OrderWitness 0.6.0 (`993406c`),
except where a later commit is named.

**This shows the integration working, not how well OrderWitness diagnoses.** The failure was written on purpose: one
test sets an environment variable and never restores it. Its cause was known before the job ran, so the finding counts
in no evaluation.

## Setup

- **The repository:** [`professor3333/orderwitness-demo`](https://github.com/professor3333/orderwitness-demo), a few
  lines of synthetic code under Apache-2.0.
  - Its CI runs the tests serially, with the recorder loaded, in the same digest-pinned Python image as the OrderWitness
    guest, from a hash-locked `requirements.txt`.
  - A failed job keeps the recorded order as the `orderwitness-events` artifact
    ([recording a project's CI run](../../docs/operations/recording-ci.md)).
  - The first commit, `561b1b6`, passed ([run 51065364019](https://github.com/professor3333/orderwitness-demo/actions/runs/51065364019)).
- **The App:** `orderwitness-professor3333`, private to the owner's account, installed on that one repository only.
  - Permissions: Actions read, Contents read, Checks write and Metadata read.
  - Events: `workflow_run`.
  - Its webhook pointed at a placeholder address until the listener ran, and at the same placeholder again afterwards.
- **The approved image:** built with `images/guest/Containerfile` from the demo's own `requirements.txt`, as
  `sha256:a500c386…`. The owner's profile names that image ID and the file's SHA-256.
- **The public address:** for the listener, a Cloudflare quick tunnel to `ow serve` on `127.0.0.1:8787`, so the
  payloads of this public, synthetic repository passed through Cloudflare. The listener itself bound loopback only.

## What happened

| Time (UTC) | Step | Outcome |
|:--|:--|:--|
| 13:54, 13:57 | GitHub sent `ping` and `installation` to the placeholder | logged by GitHub as "failed to connect to host" (502), payloads kept ([#170](https://github.com/professor3333/OrderWitness/issues/170)) |
| before 14:00 | An unsigned request was sent through the tunnel from this machine | `refused, missing_header (400)`, nothing stored |
| 14:00 | The `ping` was redelivered to the listener | `ignored, ping (200)`, so its signature checked out |
| 14:01 | Commit `9eb3dc4` added a command-line greeting whose test sets `DEMO_GREETING_STYLE`; [run 51076372485](https://github.com/professor3333/orderwitness-demo/actions/runs/51076372485) failed | the `requested` and `in_progress` deliveries were ignored; `completed` was **recorded (202)**; a `check_suite` GitHub sent unasked was refused (400), the bug fixed in [#172](https://github.com/professor3333/OrderWitness/pull/172) |
| 14:01–14:02 | One `ow work` pass, 19 s, with the load average at 22 | fetched the run's stream and captured the incident, snapshotted the commit (14 files), ran the job on the approved image with the fixed policy and no model: **a mechanism claim on `env:DEMO_GREETING_STYLE` after 5 of 24 replays** ([log](work-1.log)) |
| 14:05 | `ow freeze`, then `ow-verifier verify`, load 35 at the start; signed at 14:05:39 | **mechanism supported**, all 15 arm outcomes as expected, seed 47937338 chosen by the verifier ([log](verify.log), [verdict](verdict.json)) |
| 14:11 | `ow replay` of the exported bundle, offline, against the snapshot | **reproduced**, every arm 3 of 3 ([log](replay.log)) |
| 14:12 | `ow review … --decision accepted`, `ow approve-check` for 24 hours, `ow publish-check` | the check was [posted](https://github.com/professor3333/orderwitness-demo/runs/157718495262) to `9eb3dc4` only: name OrderWitness, conclusion **neutral**, digest `2e1171d8…` ([check](check.json)) |
| 14:12 | `ow publish-check` again | `already published`, nothing posted |
| 14:13 | The refused `check_suite` was redelivered to a listener running #172 | `ignored, unsupported_event (200), as first answered` |
| 14:14 | A second `ow work` process | the finished job shown again from the ledger in 2 s: **0 replays paid, 5 from the record** ([log](work-2.log)) |

Times come from GitHub's delivery log, the verdict's signing time, the job's trace and the end of each command's
log. The listener's own lines are in [serve.log](serve.log), and GitHub's view of every delivery, without payloads, is in
[deliveries.json](deliveries.json).

The review and the approval were the owner's decisions to make. The owner delegated both. The review is stored in the
[bundle](orderwitness-demo-claim-DEMO_GREETING_STYLE/reviews.jsonl) with no reviewer name, as `ow review` records it,
and the approval is recorded under the owner's GitHub name.

## Milestone 6's exit criteria

| Criterion | Shown by |
|:--|:--|
| End-to-end CLI | delivery, fetch, snapshot, job, verification, review, approval and check, above |
| One authorized install on an owned test repository | the App installed on `orderwitness-demo` alone; its installation reaches that one repository |
| Neutral check | posted with conclusion `neutral`, beside CI's own failed check, which it does not change |
| Rejection path | an unsigned request refused live, an unasked event refused (then fixed), a delivery from another installation refused in the tests; a review can also reject a finding |
| Resumable run | the second worker paid for nothing |
| Rollback | rehearsed separately, back to 0.5.0 ([ADR 0039](../../docs/decisions/0039-rolling-back-a-release.md), [results](../rollback/README.md)) |
| Publication cannot cross a repository or commit | the check is rendered from the signed verdict, approved by its digest, and posted to the verdict's own commit with a token limited to that repository |

## Files

- `verdict.json`, `candidate.json`: the signed verdict and the candidate it judged.
- `orderwitness-demo-claim-DEMO_GREETING_STYLE/`: the exported bundle with its review.
- `check.json`: what was posted, where, and under whose approval.
- `*.log`: the commands' output, with local paths written as `$LEDGER` (the job ledger) and `$CONFIG` (the intake
  configuration folder).
