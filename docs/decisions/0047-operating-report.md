# ADR 0047: A daily operating report, read from the job ledger

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0012](0012-job-ledger.md), [ADR 0038](0038-traces.md)

## Context

The blueprint asks for a daily operating report: queue depth, lease expiry, startup p95, CPU, model parse errors,
repeated probes, verifier disagreement and verified reports per dollar, broken down by image, model revision, prompt
and task stratum. It also asks for alerts on policy leakage, a failed verifier invariant or a sudden rise in setup
failures ([#198](https://github.com/professor3333/OrderWitness/issues/198)).

Two commands cover parts of this. `ow status` describes one ledger's runs as they stand. `ow traces` summarizes a
trace file: span durations, refused decisions, repeated tool calls and replays answered from the record. Nothing
reports on a period from the ledger, though the ledger is the authority on what a job spent and what is still in
flight. A job lost to a sleeping laptop shows how much that matters: its run stays in `exploring` with an attempt
dispatched and never settled, until someone looks.

## Decision

**`ow report --ledger PATH` reports on the hours before now, reading only.** `--hours N` sets the period, 24 by default.
The ledger is opened as `ow status` opens it: query-only, never created or migrated, so a worker can go on writing.
A ledger of any schema this build knows is read as it is, and the sections an older schema has no table for are
empty.

**The period always ends when the report is made.** A run's lease is renewed without an event, so the ledger cannot
say which leases were live at some earlier moment. The report therefore reads the queue, the leases and what is in
flight as they stand, and counts what happened in the period. Each fact belongs to the moment it happened: an
attempt to the moment it settled, a run to its admission and to its closing event, a delivery to its receipt.

**It reads the ledger and the receipts beside it, and only fields the controller already trusts.** From a replay's
receipt it takes the timeout flag, whether the stream finished cleanly, the wall time and the image ID. From a
decision's receipt it takes the pinned model, the provider's outcome, the finish reason, the token counts, the
retries and the wall time. It never reads a replay's output, a model's text or a test's node ID, so the report names
no project code and no guest output. It also checks that each committed attempt's receipt is there, with the digest
the ledger committed.

**The report has two parts:**

- **Now:** runs by phase; leases live; leases expired with attempts still reserved or dispatched; deliveries waiting
  for a fetch or a snapshot; publications dispatched with no answer recorded.
- **In the period:**
  - intake: deliveries by answer, fetches and snapshots by outcome;
  - runs admitted, and runs closed by verdict; lease claims and cancellation requests;
  - attempts settled, by kind and state, with what they spent, and what lost attempts were charged;
  - replays per image: count, timeouts, replays that did not finish cleanly, and wall-time p50 and p95;
  - decisions per pinned model: count, outages, finish reasons, retries, tokens, and wall-time p50 and p95;
  - approvals given, checks published;
  - runs admitted per policy hash, with their verdicts so far.

Percentiles are nearest-rank, as in `ow traces`, so a small count is never interpolated past a measurement.

**It ends with what needs attention, and the exit status says whether anything does.** Exit status 0 means nothing
does, and 1 means the list is not empty. The list names:

- a run whose lease expired while an attempt was still reserved or dispatched;
- an attempt lost in the period, which is charged at its worst case;
- a committed attempt whose receipt is missing, or is not the receipt the ledger committed;
- more replays that timed out or did not finish cleanly than in the period before, by at least three, and at least
  twice the period before's share of its replays (a period before with no replays counts as a share of none);
- a publication dispatched over ten minutes ago with no answer recorded.

`--json FILE` also writes the report as JSON, so a day's report can be kept.

**What it leaves out, and says so:** CPU time, which no receipt records; refused model decisions and repeated tool
calls, which only traces hold (`ow traces`); and the verifier's disagreement with a job's claim, which the verifier
records, not the job ledger; and deliveries refused before they were stored, for their size, headers or signature,
which [ADR 0031](0031-webhook-intake.md) keeps out of the ledger so that unauthenticated requests cannot fill it.
Verified reports per dollar are left out while the ledger records no paid inference,
because a cost of nothing makes the ratio undefined.

## Alternatives considered

- **Build the report from traces.** Traces hold the timeline but not spend, and a job can run without `--trace`. The
  ledger always exists, and its numbers are the ones a budget is held to.
- **A long-running service with alert hooks.** The deployment is one machine with one worker; a command that a timer
  or a person runs, and whose exit status says whether anything needs attention, is enough. A service can call it.
- **Fold it into `ow status`.** `ow status` answers "what is this ledger doing now"; a report answers "what happened
  in this period, and what needs attention". Keeping them apart keeps both outputs short.

## Consequences

- An operator can run `ow report` daily, or from a timer, and act on its exit status.
- The report reads receipts, so a period with many replays reads many small files; it never writes.
- What the report cannot see is named in it, so an empty attention list does not claim more than the ledger shows.
