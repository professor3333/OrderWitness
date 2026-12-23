# ADR 0028: Backing up a ledger, and restoring it without paying twice

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0012](0012-job-ledger.md) (the ledger) and [ADR 0027](0027-cancelling-a-job.md) (cancellation)

## Context

The blueprint asks for the ledger and its immutable files to be backed up together "via the SQLite backup API", and
for a restore to be tested by replaying what was backed up. Backup and restore is a Definition of Done item, and the
README lists it under milestone 6. Nothing does it yet.

A ledger is more than its database. It is a SQLite file in WAL mode, plus up to three stores beside it:

- `PATH.receipts`: the replays' receipts;
- `PATH.decisions`: the model's replies;
- `PATH.submissions`: the claim each run froze.

Each store holds one file per attempt or run, and each file is written and flushed before the ledger hears of it
(ADR 0012). The receipts are what make a replayed job free. Without them, a replay of a job is refused at its first
step.

Two things make a plain copy unsafe:

- **A copy taken while a worker writes** can catch the database and its write-ahead log at different moments.
- **A restored copy is older than the ledger it came from.** The original may have gone on after the copy: replays
  run, model calls paid. If a job could resume from the copy, it would find no record of those steps and pay for them
  again. Invariant 3 forbids exactly that: a crash must not buy another run, and a restart cannot reset spend.

## Decision

**`ow backup --ledger PATH --to DIR` copies the database first, with SQLite's online backup API**, in one step and
over a read-only connection. That gives a consistent snapshot even while a worker writes. The copy is stored as a
single file, with no log beside it.

**Then it copies the stores.** The order matters. Every receipt is on disk before its attempt is committed, so every
receipt the snapshot's committed attempts name is already there when the stores are copied. A receipt written after
the snapshot is copied too. That is harmless: on a restore it is found the way resuming finds a receipt (ADR 0012).
Files still being written (`.tmp`) are skipped.

**It checks the copy before calling it a backup:**

- SQLite's integrity check passes;
- every committed replay and model decision has its file in the copy, with the digest the ledger committed;
- every run that froze a claim has it.

Reads keep no file, because their answers come again from the pinned source tree.

**It writes a manifest last.** The manifest holds the backup's time, the schema version, the counts of runs, attempts
and events, the runs that could still spend, and the SHA-256 and size of every file. It holds no absolute path. The
directory is built under a temporary name and renamed into place, so `DIR` either holds a whole backup or does not
exist.

**`ow restore DIR --ledger PATH` never overwrites.** It refuses if `PATH` or any of its stores exists. It checks every
file against the manifest, refuses a missing or extra file, and copies them into place. Then it opens the ledger,
which upgrades an older schema as usual (ADR 0027), and checks its integrity.

**A restore stops every run the backup held where it could still spend.** Only runs that are `queued`, `preparing` or
`exploring` can reserve anything. Each of them gets a cancellation request, "restored from a backup taken at T; what
this run did after it is unknown", and is closed as `cancelled` the way `ow cancel` closes a run (ADR 0027).

- A run whose recorded lease has not ended yet waits for it, as in ADR 0027, and `ow cancel` closes it once the
  lease ends.
- Runs that are `verifying`, in `review` or `inconclusive` are left as they were, and so are closed runs. None of
  them can reserve anything again. A claim frozen before the backup stays in its store, ready for the verifier.

**A restore is tested by replaying jobs from the restored copy.** They must give the same reports as from the
original, and pay for nothing.

## Why a restore stops open runs

A backup is a moment. The restored ledger's totals are those of that moment, so they are a lower bound on what the
original spent. Stopping the runs that could still spend keeps it that way: the restored ledger never pays again for a
step the original may already have taken.

To go on with an investigation that was open, start a new run in a fresh ledger. The blueprint treats extending a
ceiling the same way: as a new approved run.

## Alternatives considered

- **Copy the files with `cp`.** A copy taken while a worker writes can hold a write-ahead log that does not match its
  database. The blueprint names the backup API.
- **Back up only the database.** Every replay of a restored job would then be refused at its first step, because its
  receipts are gone.
- **Leave restored runs open, marked as restored.** A worker resuming one would pay again for steps the original may
  already have paid for. This is the case invariant 3 rules out.
- **Restore over an existing ledger.** That would destroy a ledger that may hold more than the backup does.

## Consequences

- A ledger can be backed up while a job runs, and restored on another machine. Jobs that finished before the backup
  replay from the restored copy for free.
- A job that was open at the backup cannot go on in the restored ledger.
- A backup holds receipts, which hold guest output and model replies. Like the ledger, it stays local and is never
  published.
- A restore adds requests and events to the restored ledger. It never changes the backup.

## Amendments

- **2026-12-23: a backup leaves guest output out**
  ([ADR 0044](0044-guest-output-expires.md)). A receipt now keeps what the guest printed in a file of its own, outside
  the digest the ledger commits. A backup copies the receipts without those files, so a backup kept for months never
  keeps raw output alive. A restored ledger replays as before, and its outputs read as purged. Receipts written by
  0.7.0 or earlier still hold their output inside, and a backup still copies them whole.
