# ADR 0040: A worker for recorded deliveries

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0034](0034-fetching-a-recorded-stream.md), [ADR 0036](0036-commit-snapshots.md),
  [ADR 0037](0037-jobs-from-deliveries.md)

## Context

A webhook delivery that the listener records reaches a job only when someone runs three commands in turn:
- `ow fetch` gets its incident;
- `ow snapshot` gets its commit's source;
- `ow investigate --delivery ID` runs the job on the approved image.

Each is safe to repeat:
- fetching skips a delivery already fetched;
- snapshotting tries again only a commit GitHub refused;
- a finished job run again replays from its ledger and pays for nothing.

What is missing is the part of the blueprint's deployment (Fig. 9) that does this as deliveries arrive: "one bounded
worker".

## Decision

**`ow work` runs one pass over the ledger, or one pass every `--every SECONDS` until it is stopped.** A pass has
three steps, in order:
1. **Fetch** every recorded delivery not yet fetched, as `ow fetch` does.
2. **Snapshot** every captured commit that has no tree, and restore any tree missing from the store, as
   `ow snapshot` does.
3. **Run the job** of every delivery whose incident was fetched, in the order the deliveries arrived. Each job runs
   exactly as `ow investigate --delivery ID` does, through the same code, with the fixed policy and no model.

**A delivery the profiles do not admit is reported, not failed.** It may be waiting for the owner to approve an image
or a new dependency file, so it stays for the next pass. Its reason is printed once per worker process, unless the
reason changes. A delivery whose job finished, with or without a claim, is not run again by the same process. A new
process shows each finished job again from its ledger, paying nothing, so its first pass doubles as a status report.

**The worker never publishes and never asks a model.** A check still needs `ow approve-check`, then
`ow publish-check` (ADR 0035). The fixed policy is the default path the blueprint asks for, and a model job stays a
deliberate `ow investigate --model` run.

**One worker per ledger.** The worker holds an exclusive lock on `LEDGER.worker.lock` for as long as it runs. A
second worker on the same ledger exits 2 at once and touches nothing. The jobs' own leases still fence each run, as
before.

**An outage ends the pass, not the worker.** If GitHub is unavailable, or the container engine does not answer, the
pass stops where it is. The ledger keeps what the step recorded, exactly as when the command runs alone: a fetch or
snapshot cut off records nothing, and a replay that never started is charged as lost. With `--every`, the next pass
carries on from there. Without it, the worker exits 3, as the commands do.

**Stopping.** `SIGTERM` or a first `Ctrl-C` lets the current step finish, then ends the worker before the next one. A
second `Ctrl-C` interrupts at once; an interrupted job resumes from its ledger on the next run. `--every` is at least
10 seconds, so a worker cannot keep calling GitHub's API in a tight loop.

## Alternatives considered

- **A queue table that the listener fills and the worker drains.** The ledger already records every delivery, fetch,
  snapshot and run. A second record of the same facts could disagree with them, so the worker reads what to do from
  the ledger itself.
- **Starting the job from the listener as each delivery arrives.** The listener answers GitHub within its timeout,
  and a job can take minutes. It also runs untrusted guests, which the listener should not do on GitHub's request
  thread.
- **Several workers at once.** The blueprint's laptop install runs one disposable guest at a time, and one worker per
  ledger is the simplest way to keep it so.

## Consequences

- The App guide adds a step: run `ow work --every 60` beside `ow serve`.
- `ow status` already lists deliveries, fetches, snapshots and runs, so it needs no change.

## Amendments

- **2026-12-23: a new process skips jobs that ended**
  ([#179](https://github.com/professor3333/OrderWitness/issues/179)).
  - The first pass of a new process no longer shows every finished job again. Doing so cost nothing, since each
    replay came from a receipt, but it printed the whole history and took longer as the ledger grew. A worker
    restarted by a service manager would have replayed everything on every restart. Both demonstrations' second
    passes showed it ([App](../../results/github-app-demonstration/README.md),
    [pull](../../results/pull-intake/README.md)).
  - A pass now names each admitted delivery's job exactly as `ow investigate --delivery` does: the incident, the
    snapshot's tree, the approved image and the fixed policy. It leaves the delivery out if that job's run is past
    exploring (verifying, review or closed), and prints one line that counts such deliveries. A run cut short
    (queued, preparing, exploring, or inconclusive before its verdict) still resumes, as before.
  - `ow status` remains the status report, and `ow investigate --delivery ID --replay` shows one job from its ledger.
