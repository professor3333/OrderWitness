# The daily operating report

`ow report` reads a job ledger and the receipts beside it, without changing either, and reports on the hours before now
([ADR 0047](../decisions/0047-operating-report.md)). A worker can go on writing while it reads.

```bash
uv run ow report --ledger ~/orderwitness/intake.db                       # the last 24 hours
uv run ow report --ledger runs/jobs.db --hours 168 --json reports/week.json
```

Exit status 0 means nothing needs attention, 1 means something does, and 2 means the ledger could not be read or
`--hours` was under 1.

## What it says

**Now** is the ledger as it stands: runs by phase, leases live, leases that ended with attempts still in flight,
deliveries waiting for a fetch or a snapshot, and checks dispatched with no answer recorded.

**In the period** counts what happened in it:

- deliveries by their answer, and fetches and snapshots by outcome;
- runs admitted and closed, lease claims and cancellation requests;
- attempts settled, by kind and state, with what they were charged;
- replays per image: how many, how many timed out or did not finish cleanly, and the p50 and p95 of their time;
- decisions per pinned model: outages, finish reasons, retries, tokens, and the p50 and p95 of their time;
- approvals given and checks published;
- runs admitted per policy hash, with their verdicts, or their phase while they are open.

Percentiles are by nearest rank, as in `ow traces`. The report reads receipts only for timing, timeouts, completion,
the image, the model, finish reasons, retries and tokens. It never prints a guest's output, a model's text or a test's
name, so it can be kept or shared.

## What needs attention, and what to do

| The report says | What it means | What to do |
|:--|:--|:--|
| a run's lease ended with attempts reserved or dispatched | Its worker stopped (it crashed, was killed, or the machine slept past the lease), and the reservation still holds the budget | Run the job again on the same ledger: resuming settles each attempt from the ledger alone, and a dispatched one whose receipt is on disk is committed at its actual cost. Past the run's deadline it can spend no more, so cancel it with `ow cancel` and start the job in a new ledger |
| a run lost attempts, charged at the worst case | A replay or decision was dispatched and no receipt came back, so the ledger charged its worst case | `ow status --ledger PATH RUN --events` shows when, and `ow sweep` finds a container it left |
| a committed attempt has no receipt, or not the one the ledger committed | A file beside the ledger was removed or changed | Restore the receipts from a backup (`ow restore`, [ADR 0028](../decisions/0028-ledger-backup-and-restore.md)), and publish nothing from this ledger until they match |
| replays timed out or did not finish cleanly more often than in the period before | At least 3 more than then, and at least twice its share of replays | Look at the machine's load (`uptime`), its memory and the engine (`docker version`). A loaded machine pushes replays past their limit |
| a check was dispatched over ten minutes ago with no answer recorded | `ow publish-check` stopped after recording the publication and before GitHub's answer | Run `ow publish-check` again: it looks for the check before posting, so it is posted once ([ADR 0035](../decisions/0035-advisory-check.md)) |

## From a timer

The exit status is what a timer needs. With cron, a report a day kept by its date:

```cron
17 7 * * * cd "$HOME/code/OrderWitness" && uv run ow report --ledger "$HOME/orderwitness/intake.db" --json "$HOME/orderwitness/reports/$(date -u +\%F).json" > /dev/null || echo "OrderWitness: the operating report needs attention"
```

cron mails whatever a job prints, so the second command's line arrives only when something needs attention or the
ledger could not be read.

## What it does not show

The report names what it cannot see. No receipt records CPU time. Refused model decisions and repeated tool calls are
only in a trace (`ow traces`, [guide](tracing.md)). The verifier records its disagreement with a job's claim, not the
job ledger. A delivery refused for its size, headers or signature is never stored
([ADR 0031](../decisions/0031-webhook-intake.md)).

[`results/operating-report/`](../../results/operating-report/README.md) has the report on four development ledgers. It
flags exactly the five jobs that the comparison's development run lost to a sleeping laptop.
