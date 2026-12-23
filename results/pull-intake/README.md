# Deliveries pulled from the App's own log, with nothing listening

[ACTUAL RESULT, 2026-12-23] A failed CI run went from GitHub to a mechanism claim on this machine, while the App's
webhook pointed at an address that never answers and nothing here listened on the network. `ow pull` and
`ow work --pull-secret-file` took the deliveries from the App's own delivery log
([ADR 0042](../../docs/decisions/0042-pulling-deliveries.md), [#170](https://github.com/professor3333/OrderWitness/issues/170)).
Every command ran once, from a clean worktree at `aa2d25a`, except the delivery-log reading at the end.

**This shows the intake working, not how well OrderWitness diagnoses.** The failure is the milestone 6 demonstration's
written-on-purpose leak ([record](../github-app-demonstration/README.md)), brought back on a branch.

## Setup

- **The App and repository:** the same as in [milestone 6's demonstration](../github-app-demonstration/README.md#setup):
  `orderwitness-professor3333`, installed on
  [`professor3333/orderwitness-demo`](https://github.com/professor3333/orderwitness-demo) only, with the approved image
  `sha256:a500c386…`.
- **The webhook URL:** `https://example.invalid/webhook`, since the end of that demonstration. GitHub logs every
  delivery to it as "failed to connect to host" (502), with the request it tried to send.
- **The ledger:** a copy of the one the listener fed on 2026-12-22, made with `ow backup` and `ow restore`
  ([start.log](start.log)). It held 4 deliveries the listener had stored, one of them a recorded failed run whose job
  had ended in a mechanism claim.

## What happened

| Time (UTC) | Step | Outcome |
|:--|:--|:--|
| 03:36:43 | `ow pull`, 5 s | **4 new deliveries from 12 logged attempts**, all sent on 2026-12-22 after the listener stopped: a `check_suite` and three `workflow_run` deliveries of a passing run, each judged as the listener would have judged it. 6 skipped: the 4 the listener had stored, the `ping`, and an `installation` event the log lists without an installation ([log](pull-1.log)) |
| 03:37 | Branch [`pull-intake-demo`](https://github.com/professor3333/orderwitness-demo/tree/pull-intake-demo) pushed with commit `c60cc55`, which reverts the fix; the workflow started on it by hand at 03:37:18 | [run 51239334831](https://github.com/professor3333/orderwitness-demo/actions/runs/51239334831) **failed**; GitHub's four deliveries for it, the last at 03:37:34, all failed to connect ([log](delivery-log.json)) |
| 03:38:10 | One `ow work --pull-secret-file` pass, 20 s | pulled 4 new deliveries from 16 attempts, and **recorded (202): run 51239334831 failed**; fetched the run's stream and captured the incident, snapshotted `c60cc55` (14 files), ran the job on the approved image with the fixed policy and no model: **a mechanism claim on `env:DEMO_GREETING_STYLE` after 5 paid replays** ([log](work-1.log)) |
| 03:38:58 | A second pass, 2 s | **pulled 0 new deliveries**, 14 skipped; both jobs replayed from their receipts, **0 replays paid** ([log](work-2.log)) |

The same pass also took up the earlier delivery's job, because the restored ledger had no source tree for its commit:
it downloaded the tree again, checked it against its recorded digest, and replayed the job from its receipts, paying
for nothing. The ledger's deliveries after both passes are in [status.log](status.log), and the job spans in
[traces.log](traces.log). The claim was not sent to the verifier; milestone 6's demonstration did that for the same
leak.

## What the log showed

After the run, the App's log held 16 attempts from the two days ([delivery-log.json](delivery-log.json)). For **all 16**,
`json.dumps(payload, separators=(",", ":"))` gave bytes whose HMAC under the webhook secret was the logged
`X-Hub-Signature-256`. They included 9 `workflow_run` attempts of 21,191 to 21,378 bytes, and the two attempts each of a redelivered
`check_suite` and a redelivered `ping`. Every attempt's `guid` matched its logged `X-GitHub-Delivery`.

That listing also showed that `delivered_at` has a varying number of fractional digits, so ordering by it as text can
be wrong within one second. Attempt IDs rise with time in all 16, so a later commit (`9adf7aa`) orders pulls by attempt
ID alone. The two pulls here were in the right order anyway: no two of their deliveries fell in the same second.

## What this does not show

- **Speed.** A pull answers when it runs. Here the pass started 35 s after GitHub's last delivery, by hand. A worker with
  `--every 60` would take up to a minute; the listener takes seconds.
- **A payload that does not serialize back.** None did. One would be refused and not stored, as the unit tests show.
- **Loss after three days.** GitHub keeps the log for three days, and nothing here waited that long.
- **New workers repeat ended jobs.** A new worker process replays every recorded job from its receipts, as milestone
  6's second pass did too. It pays for nothing, but its output grows with the ledger
  ([#179](https://github.com/professor3333/OrderWitness/issues/179)). A later change makes a new worker skip jobs that
  ended ([ADR 0040, amended](../../docs/decisions/0040-delivery-worker.md#amendments)).
