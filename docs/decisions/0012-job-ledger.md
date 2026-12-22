# ADR 0012: A SQLite job ledger with worst-case reservations and fenced leases

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

Every replay so far was started by a command that ran to completion or died. Nothing recorded what a job had
already spent, so a crash, a retry or a second worker could quietly buy more replays than the budget allowed. The
blueprint's runtime milestone makes the execution ledger the authority for a job, and three of its invariants depend
on it:

- **The ledger is authoritative.** Model messages and console output are views of it. A correction appends an event;
  it never rewrites one.
- **A crash must not buy another run.** Worst-case cost is reserved before every execution and every model call. A
  restart cannot reset spend or wall time. A paid request whose acknowledgement was lost stays charged at its worst
  case.
- **Fencing.** A worker whose lease expired cannot amend the ledger, and a unique `(run, seq)` and dispatch key
  prevent duplicate commits.

The local model is the other item left in the vertical slice, but it cannot come first: its calls must be reserved
before they are made, so it needs the ledger.

## Decision

**One SQLite database, in WAL mode, written only inside `BEGIN IMMEDIATE` transactions.** The standard library's
`sqlite3` is enough for one dispatcher per machine: no server, and public-domain storage. Postgres waits until
writers contend. Tables are `STRICT`, the schema version lives in `user_version`, and a ledger from another version
is refused rather than migrated silently.

**Budgets are integer vectors.** A charge has six dimensions: model decisions, executions, tool calls, input
tokens, output tokens and API cost in micro-dollars. Each run stores its limit, what it has spent and what it holds
reserved, per dimension, as columns, and a `CHECK` constraint makes the database itself refuse
`spent + reserved > limit`. The defaults are the blueprint's: 12 decisions, 24 executions, 48 tool calls, 32,000
input and 3,000 output tokens, $0.15, and a 20-minute deadline. Deadlines are stored as absolute wall-clock times at
admission, so a restart cannot move them. Nothing new is reserved in the last 5 minutes, which are kept for the
verifier; its 15 launches belong to its own fixed schedule, and the controller has no way to spend them.

**An attempt is reserved, dispatched, then settled.**

| State | Meaning | Charge |
|:--|:--|:--|
| `reserved` | written in the same transaction that holds its worst case; this row is the durable outbox | held as reserved |
| `dispatched` | recorded *before* the effect starts | held as reserved |
| `committed` | its receipt digest was recorded, once | actual cost spent, reservation returned |
| `released` | never dispatched, so nothing ran | reservation returned |
| `lost` | dispatched, but no receipt came back | **worst case spent** |

Because dispatch is recorded before anything runs, a `reserved` attempt is known not to have started and can be
released, while a `dispatched` one may have run, or been billed, and is charged in full unless its receipt is found.
An action cannot be committed at more than it reserved, and a receipt digest is recorded for one attempt only. Each
attempt's kind fixes the shape of its cost: a probe is one execution and one tool call, a read is one tool call, a
decision is one model call with its tokens. Reservations are made only while a run is preparing or exploring.

The caller derives each attempt's dispatch key from the run, the step and the action's digest. Reserving the same
key for the same action again returns the existing attempt, so a worker that derives its next action again after a
crash holds one reservation, not two. A key that already names another action is refused. A retry after a loss is a
new attempt with a new key, paid from what remains.

**Leases carry a fencing token.** Claiming a run's lease increments its fence, a restarted worker's own claim
included. Every write names the worker and fence it holds, and the transaction checks both against the run, along
with the lease's expiry. A worker that lost its lease gets a typed error and changes nothing. Renewing a live lease
only extends its expiry.

**Events are append-only and contiguous.** Every change to a run's phase, fence, budget or attempts appends one event
in the same transaction: the next sequence number, the writer's fence, a canonical JSON payload and its SHA-256. A
run moves queued, preparing, exploring, verifying, review, as in the blueprint's lifecycle, and preparing,
exploring or verifying may instead become inconclusive. A mechanism or order-witness verdict closes a run only from review, an
inconclusive or unsupported verdict only from inconclusive, and cancellation, staleness or a policy denial from any
open phase. A run closes only once every attempt is settled.

**The database refuses what the Python layer must never do.** Constraints and triggers abort: spending past a
limit; lowering spending or a fence; changing a run's binding, limits or deadline; reopening a closed run; changing
a settled attempt or an attempt's worst case; skipping or reversing an attempt's states; deleting a run, attempt or
event; updating an event; and an event number that is not exactly one more than the last.

**Resuming is reconciliation, not repetition.** A resumed worker first compares the run's source SHA, image and
policy with what it was given and refuses on any difference, before changing anything. It then claims a new lease,
releases `reserved` attempts, commits `dispatched` attempts whose receipts it can find, and marks the rest `lost` at
worst case, including any whose receipt the ledger refuses. It reports whether the deadline has passed. Approval
expiry is not checked yet, because nothing is approved yet.

**Admission is idempotent.** A run is keyed by tenant and job key, a digest of the repository, SHA, incident digest
and policy version. Admitting the same job again returns the saved run, and the same key bound to other inputs is a
conflict. A duplicated submission or webhook delivery therefore maps to one run.

## Consequences

- Fault injection is a unit test: a child process claims, reserves or dispatches, and dies with `os._exit`, once in
  the middle of a transaction. The parent resumes from the database file alone.
- A stateful property test drives random reservations, dispatches, commits, releases, losses, crashes with resumes,
  and writes from stale workers. It checks that spending never exceeds a limit, that reservations equal the open
  attempts' worst cases and spending the settled attempts' charges, that lost attempts cost their worst case, and
  that events stay contiguous with non-decreasing fences.
- Nothing used the ledger at first. Search came next (see the amendment); model calls follow.
- Not decided here: artifacts, reviews and webhook deliveries from the blueprint's storage contract. They get their
  tables when their features arrive.

## Amendments

- **2026-12-12: search runs through the ledger, on request.** `ow search --ledger PATH` makes a search one
  ledger job. The job is the incident on one source tree and image, under one strategy and replay limit: the task
  hash covers the manifest, the image and the tree, as the blueprint's task IDs do. A rebuilt image, a changed tree,
  another strategy or a larger limit is a new job; extending a ceiling is a new run.
  - Each probe is reserved at its worst case (one execution and one tool call), dispatched, replayed, and its
    receipt written and flushed to disk under `PATH.receipts/` before it is committed with the receipt's SHA-256.
    Receipts hold guest output, so they stay local. A probe's dispatch key is the run, the probe's position in the
    search, the digest of its order and, after a loss, a retry number.
  - Searching the same job again resumes it. Search is deterministic in its probes' outcomes, so it asks for the same
    probes in the same order. Each one already committed is answered from its receipt, checked against the
    committed digest, labelled `reused` in the report, and costs nothing. Reuse serves exploration only: the
    witness and the verifier still run fresh trials, and a stored receipt never counts as a repetition.
  - A worker that dies after a replay leaves its receipt behind, and the next search commits it. A probe that left
    no receipt is lost at its worst case, and the search's own limit shrinks by every lost probe, so the ledger's
    limit holds.
  - Every search on a machine works as the same worker, so after an interrupt the next search takes the lease back at
    once. An older process still searching is fenced out at its next write.
  - A search does not close its run. A polluter is where the witness and the verifier start, and they do not use
    the ledger yet. Past its deadline, a job still answers from its receipts but buys no more replays.
  - Without `--ledger`, `ow search` is unchanged.
- **2026-12-22: cancellation, and schema version 2.** A run can be asked to stop without its lease. From then on
  `reserve()` refuses it, so its job stops before its next paid step and closes the run as cancelled. The request is
  a row in a new append-only table, which is added to a version 1 ledger when it opens
  ([ADR 0027](0027-cancelling-a-job.md)).
- **2026-12-22: backup and restore.** `ow backup` copies a ledger with SQLite's online backup API, then the stores
  beside it, and checks every committed receipt against its digest. `ow restore` writes only to a new path and cancels
  each run that could still spend, because the original may have paid for steps after the backup
  ([ADR 0028](0028-ledger-backup-and-restore.md)).
