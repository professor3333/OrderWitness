# ADR 0027: Cancelling a job: a request in the ledger, honoured before the next paid step

- **Status:** Accepted
- **Date:** 2026-12-22
- **Amends:** [ADR 0012](0012-job-ledger.md) (the ledger's schema becomes version 2)

## Context

The blueprint's contract for cancellation is that it "kills the process group, discards the overlay and keeps a partial
audit". The [evaluation](../evaluation.md) lists cancellation among the reproducibility gate's fixtures, and
milestone 4 asks for a demonstration ([#142](https://github.com/professor3333/OrderWitness/issues/142)).

The ledger already has a `cancelled` verdict, which may close a run from any open phase (ADR 0012), but nothing can ask
for it. A job runs as one `ow investigate` process that holds the run's lease for five minutes at a time. Whoever wants
to cancel it is another process, without the lease, so the fence rightly refuses any write it makes to the run.

Every replay, model call and read a job pays for passes through one door: `reserve()`, which holds the action's worst
case before anything runs.

## Decision

**A cancellation is a request recorded in the ledger.** It is a row in a new table: the run, when it was asked for, the
run's fence at that moment, and a reason. Anyone who can open the ledger may write it, without the lease, because it
changes nothing the lease protects: it spends nothing and moves no phase. A run has at most one request, and asking
again returns the first. A closed run refuses one. Like the rest of the ledger, requests are never updated or deleted,
and the database enforces it.

**Once a run has a request, `reserve()` refuses its next action** with a typed `CANCELLED` error. Since every paid step
reserves first, this one check stops replays, model calls and reads alike. It stops whichever worker holds the run,
including one that resumes it later.

**The job closes the run as `cancelled` at that point.** It freezes nothing, neither a claim nor the best pair, because
cancelling withdraws the question. Everything it did stays: every receipt, event and charge. That is the partial
audit. A job that reaches its end without reserving again, for example with a claim ready to freeze, checks for a
request before it freezes or closes anything, and closes the run as cancelled instead.

**`ow cancel --ledger PATH RUN` records the request.** If another worker holds a live lease, it reports that the worker
stops at its next step. If none does, because the worker died, never started or finished its search, `ow cancel` takes
the lease and closes the run itself. First it settles the open attempts the way resuming does (ADR 0012): a reserved
attempt is released, and a dispatched one is committed if its receipt is found and charged its worst case if not.

**A replay of a cancelled job shows the steps it took and ends where its record ends,** which is where the request
took effect. It pays for nothing.

**The step in flight is not killed.** The canceller is a separate process that knows neither the worker's process nor
its container, and a replay killed halfway gives a receipt that shows nothing. Each step is already bounded: a replay
by its 15 s limit, a model call by its own. When the replay ends, its container and scratch copy are removed, as after
every replay, so the overlay is discarded either way. A worker killed by a signal takes the path the ledger already
covers: the next worker charges the attempt in flight its worst case, and `ow sweep` removes a container left behind.

### Why a table, and not a new kind of event

Every existing ledger checks the kind of each event against a fixed list, and SQLite cannot change a check without
rebuilding the table. Rebuilding an append-only history is what the ledger's triggers exist to prevent. A new table
can be added to an existing ledger, so version 1 ledgers still open: the new build adds the table and records version
2. Earlier results are replayed from copies of their ledgers, so they must keep opening. The run's closing event
names the request.

## Alternatives considered

- **A signal to the worker's process.** It needs the worker's process ID and the same machine, and the run of a worker
  that has already died stays open. A request in the ledger reaches a live worker and a dead one alike.
- **Closing the run from `ow cancel` while another worker holds it.** Its fence would make the worker's next write
  stale, which is safe, but the step in flight would be charged its worst case, and the ledger closes a run only once
  every attempt is settled.
- **Waiting for the lease to expire.** That can take five minutes, and a live worker renews it.

## Consequences

- The ledger's schema is version 2. This build opens version 1 ledgers by adding the table. Earlier builds refuse
  version 2 ledgers, as they refuse any version they do not read.
- The job's report gives the stop `cancelled`, and the run closes with the `cancelled` verdict.
- `ow cancel` covers jobs on this machine's ledger. The HTTP gateway's `POST /v1/runs/{id}/cancel` and duplicate
  webhooks belong to milestone 6.
