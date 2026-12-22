# Backing up and restoring a job ledger, on real ledgers

[ACTUAL RESULT, 2026-12-22] [ADR 0028](../../docs/decisions/0028-ledger-backup-and-restore.md) was tried on real
ledgers at commit `0c075a1` ([`commit.txt`](commit.txt)), in two parts:

- **A:** the three ledgers of [policy 6's run](../job-loop-policy6/README.md), backed up and restored, then all 24 of
  their jobs replayed from the restored copies.
- **B:** a job's ledger backed up while the job ran in containers, restored, then the job run again from the copy.

## A: 24 recorded jobs replay from restored copies

Policy 6's three ledgers have schema version 1, and their 24 jobs ran on 2026-12-20. Each ledger was backed up with
`ow backup` and restored to a new path with `ow restore`.

| Arm | Runs | Attempts | Events | Receipts | Model decisions | Frozen claims |
|:--|--:|--:|--:|--:|--:|--:|
| fixed | 8 | 80 | 280 | 80 | 0 | 8 |
| 1.5B | 8 | 80 | 280 | 65 | 15 | 8 |
| 7B | 8 | 118 | 395 | 81 | 35 | 7 |

- **Each backup checked out.** Every receipt, model decision and frozen claim the ledger committed was in the copy,
  with the digest the ledger had committed ([`a/fixed/backup.txt`](a/fixed/backup.txt) and the other arms).
- **The originals did not change.** Each original ledger file had the same SHA-256 after its backup as before it
  ([`timeline.txt`](timeline.txt)).
- **No restored run was cancelled.** Every run had either frozen its claim for the verifier or closed, so none could
  still spend ([`a/fixed/restore.txt`](a/fixed/restore.txt)). Opening each copy upgraded it to schema version 2.
- **All 24 jobs replay identically from the restored copies,** and none paid for anything
  ([`a/compare.json`](a/compare.json)). A replay matched its recorded report in its run, policy, model, end, claim,
  steps, stop, verdict, spending and limits, and took all 276 of its steps from the record.

One of the 24 replays exited with status 1: the 7B's vcdriver job. It is recorded as closed, inconclusive, because its
replays hit their time limit before the failure was checked, and its replay reports the same thing.

## B: a backup taken while a job ran

The job was config-better's incident
([`config-better-xdg-cache`](../../benchmark/public/config-better-xdg-cache.json)), in containers, with the fixed
policy.

1. `ow backup` ran while the worker was running, once three replays had been committed. The snapshot held one run, three
   committed replays and a fourth in flight ([`b/backup.txt`](b/backup.txt)). The fourth replay's receipt was not on
   disk yet, so the backup holds three receipts.
2. The job went on in the original ledger and froze its claim after 11 replays
   ([`b/investigate.txt`](b/investigate.txt)).
3. `ow restore` gave the run in the copy a cancellation request: "restored from a backup taken at 03:08:55; what this
   run did after it is unknown". It exited 1, because the lease recorded in the backup had not ended yet
   ([`b/restore.txt`](b/restore.txt)).
4. `ow investigate` was then run again on the copy. Its worker took back the lease recorded in the backup, as the same
   worker may. It found the request, took its three steps from the record, and closed the run as cancelled. It paid
   for nothing ([`b/again.txt`](b/again.txt)).

| | Phase | Verdict | Replays spent | Attempts |
|:--|:--|:--|--:|:--|
| The original | `verifying` | | 11 | 11 committed |
| The restored copy | `closed` | `cancelled` | 4 | 3 committed, then the one in flight charged in full |

The copy's spending is a lower bound on the original's, as the ADR says it must be: 4 replays against 11. The copy
never paid for the seven replays the original ran after the backup ([`b/ledgers.json`](b/ledgers.json)).

## What this does not show

- **The backups never left this machine.** No backup was restored on a different machine.
- **The interrupted restore and the damaged-backup checks** are covered by unit tests, not by this run.
- **No timings are claimed** beyond the whole run's 21 s ([`timeline.txt`](timeline.txt)).

## Files

| File | What it holds |
|:--|:--|
| [`timeline.txt`](timeline.txt) | Each step, its exit status, and whether each original ledger file was unchanged |
| `a/<arm>/backup.txt`, `restore.txt` | What `ow backup` and `ow restore` printed for each arm |
| [`a/compare.json`](a/compare.json) | Each replayed job against its recorded report |
| `b/*.txt` | What each command printed in part B |
| `b/report.json`, `b/again.json` | The job's report in the original, and from the copy |
| [`b/ledgers.json`](b/ledgers.json) | The run in the original and in the copy: phase, verdict, spending, attempts, workers and request |

The backups, ledgers and receipts stay local, because receipts hold guest output and model replies.
