# Cancelling a job, on a real incident

[ACTUAL RESULT, 2026-12-22] [ADR 0027](../../docs/decisions/0027-cancelling-a-job.md) was run on a real incident, in
containers. Two jobs ran on config-better's incident
([`config-better-xdg-cache`](../../benchmark/public/config-better-xdg-cache.json): `kade-robertson/config-better` at
`c14638d`, 14 tests in the captured order), each in a fresh ledger. Both ran at commit `d82975c`
([`commit.txt`](commit.txt)) with the recipe's image and the fixed policy, without a model.

- **A** cancels a job while its worker runs.
- **B** kills the worker with SIGKILL during a replay, then cancels the job.

| | A: a live worker | B: a worker that died |
|:--|:--|:--|
| What happened | `ow cancel` while the job ran, after its first two replays were committed | the worker was killed during its fourth replay; `ow cancel` at once, then again once the lease ended |
| First `ow cancel` | exit 1: `ow-investigate` holds the run | exit 1: the dead worker's lease was still live |
| Who closed the run | the worker, before its next reservation | `ow cancel`, as `ow-cancel`, 301 s later |
| Replays committed | 3 | 3 |
| Replays charged in full | 0 | 1, the one in flight |
| Verdict | `cancelled` | `cancelled` |
| A replay of the job | the 3 steps from their receipts, nothing paid | the 3 steps from their receipts and the lost one as `SETUP`, nothing paid |

## A: the worker stops itself

In A, the request was recorded at 02:46:56.651 UTC. The job's third replay had been reserved at 02:46:56.191, before
the request, so it ran and was committed. The job reserved nothing after that. It closed the run as cancelled at
02:46:57.137, and the closing event names the request ([`a/ledger.json`](a/ledger.json)). The run was closed under
fence 1, the fence recorded with the request, so the worker the request was meant for closed it.

The job had checked both references, the victim alone and the captured order, and had begun to narrow the order. A
cancelled job freezes neither a claim nor a pair ([`a/investigate.txt`](a/investigate.txt)). Asked again, `ow cancel`
reported the run already closed as cancelled and exited 0 ([`a/cancel-2.txt`](a/cancel-2.txt)). Replaying the job
showed the same three steps from their receipts and paid for nothing ([`a/replay.txt`](a/replay.txt)).

## B: `ow cancel` closes it

In B, the worker was killed at 02:47:00.959 UTC with three replays committed and the fourth dispatched. The first
`ow cancel` recorded the request and reported that `ow-investigate` held the run until 02:52:00
([`b/cancel-1.txt`](b/cancel-1.txt)). The killed worker printed nothing.

Once that lease had ended, `ow cancel` took the lease as `ow-cancel` under fence 2. It settled the dispatched replay,
which had no receipt, as lost, and closed the run ([`b/cancel-2.txt`](b/cancel-2.txt),
[`b/ledger.json`](b/ledger.json)). A replay's worst case is its actual cost, one execution and one tool call, so
charging it in full cost nothing more. The difference matters for a model decision, whose worst case is every output
token and the input it was sent.

Replaying the job showed the three committed steps from their receipts, then the lost replay as `SETUP`, as every lost
replay is shown ([`b/replay.txt`](b/replay.txt)). The killed worker had left its container in the `created` state.
`ow sweep --older-than 60` listed it and `--remove` removed it ([`b/sweep.txt`](b/sweep.txt),
[`b/sweep-remove.txt`](b/sweep-remove.txt)).

## What this does not show

- **The step in flight was not killed in either case.** In A it finished within its time limit; in B it died with its
  worker. ADR 0027 explains why the canceller does not kill it.
- **A dead worker's run waits for its lease to end.** In B, that was five minutes.
- **No timings are claimed.** The host was busy with other work: 29% of memory free and a load average of 20 when the
  run started ([`timeline.txt`](timeline.txt)).

## Files

| File | What it holds |
|:--|:--|
| [`timeline.txt`](timeline.txt) | Each step of the run and its exit status, with the host's state at the start |
| `a/`, `b/` `report.json`, `replay.json` | The job's report from its worker (A only; B's worker was killed) and from the replay |
| `a/`, `b/` `*.txt` | What each command printed |
| `a/`, `b/` `ledger.json` | The run, its request, its attempts and every event, read from the ledger without writing to it |

The receipts stay local, because they hold guest output.
