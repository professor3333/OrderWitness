# ADR 0044: Guest output is kept apart from its receipt, and expires

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0012](0012-job-ledger.md), [ADR 0028](0028-ledger-backup-and-restore.md)

## Context

Every paid replay leaves a receipt beside the ledger, in `LEDGER.receipts/`. The receipt holds the recorder's events
and the last 8 KiB the guest printed. That output can hold a value of the project's state: pytest prints both sides of
a failed comparison. It can also hold lines of the project's source, from a traceback. The receipts never leave the
machine. Still, the blueprint asks that raw logs be purged after a retention window, by default after seven days.
Until now the receipts were kept for good.

Nothing reads that output once the replay is over:

- the model sees what `observe` makes of a receipt's events, never the output;
- the classifier, the search and every verdict use the events alone;
- a replay of the job, from its receipts, uses the events too.

The output is there for a person who wants to know why a replay went wrong, for example why its container never
started.

What blocks removing it is the receipt's digest. The ledger commits the digest of the stored text. A replay refuses a
receipt whose text no longer has that digest ([ADR 0012](0012-job-ledger.md)). Take the output out of a stored
receipt, and the job can no longer be replayed.

## Decision

1. **A new receipt keeps its output in a file of its own.** The receipt store writes the output to `NAME.out` beside
   the receipt `NAME.json`, durably and first. Then it stores the receipt with an empty output. The digest the ledger
   commits is that of the receipt without its output, so removing the output never changes it. The receipt's format
   is unchanged, and 0.7.0 still reads it, so a rollback keeps working.
2. **A metered runner returns the receipt as it was stored, without its output,** both when it pays for the replay
   and when it replays it from the store. A job sees exactly the same receipt either way.
3. **`ow purge --ledger PATH [--days N] [--remove]`** lists the outputs whose replay settled at least `N` days ago
   (default 7), and removes them with `--remove`. Like `ow sweep`, it lists before it removes.
   - **Age comes from the ledger**, which records when each attempt settled. File times are not used, because
     copying a file resets them. An output whose attempt has not settled yet is left alone. An output that no attempt
     in the ledger names is aged by its file's modification time.
   - **Purging writes nothing to the ledger.** The output is not evidence, and its removal changes nothing the ledger
     records. Recording it would also need a new schema, which 0.7.0 refuses to open.
4. **A backup leaves the outputs out.** A backup may be kept far longer than seven days, so it must not keep raw
   output alive. A restored ledger replays as before, and its outputs read as purged.
5. **Receipts written before this change keep their output inside.** They cannot shed it without breaking the
   committed digest. `ow purge` counts them and leaves them alone. Removing them would end the job's replay, which is
   for their owner to decide.

## Alternatives considered

- **Stop keeping guest output.** This is the simplest option and the most private. But a replay whose container
  never started, or whose pytest could not collect, would leave nothing to read in a job's record.
- **Redact the output instead.** A redactor cannot tell which strings in a test's output are state values, and
  redacting only what looks like a credential would keep the rest.
- **Digest receipts without their output.** Every receipt already stored would then fail its check, and every
  existing ledger would lose its replay.
- **A purge table in the ledger.** This would be an audit trail of removals. But it needs ledger schema 7, so 0.7.0
  would refuse the ledger on rollback. It would also record the loss of something no verdict depends on.

## Consequences

- Nothing runs `ow purge` on a schedule. An owner who keeps a ledger, such as the intake ledger that `ow work`
  writes, runs it from their own scheduler: `ow purge --ledger PATH --remove`.
- Model replies (`LEDGER.decisions/`) are outside this decision. The model never sees guest output, so its replies
  cannot hold any. Source snapshots are outside it too: they are the project's own code, which its owner already has.
- An output removed by hand counts as purged. A receipt whose output file is missing still replays.
