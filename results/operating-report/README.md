# The operating report on four development ledgers

`ow report` ([ADR 0047](../../docs/decisions/0047-operating-report.md)) read copies of four job ledgers that published
runs left, with the code at commit `4fc780b`, on 2026-12-23. Each report covers the 720 hours before it was made, which
holds the whole of its run. The ledgers and their receipts stay local, because receipts hold guest output and model
replies. The reports name runs, images, policies and pinned models by ID and digest, and hold no test name and no
output.

| Ledger | From | Runs | Replays read | Decisions read | Needs attention | Seconds |
|:--|:--|--:|--:|--:|:--|--:|
| [`plain.json`](plain.json) | the plain-search arm of [the comparison's development run](../job-loop-plain/README.md) | 37 | 307 | 0 | 3 leases that ended with a replay dispatched | 0.61 |
| [`fixed.json`](fixed.json) | the fixed arm of that run | 37 | 272 | 0 | 2 leases that ended with a replay dispatched | 0.35 |
| [`1.5b.json`](1.5b.json) | the 1.5B arm of [the model run](../job-loop-models/README.md) | 32 | 230 | 21 | nothing | 0.34 |
| [`7b.json`](7b.json) | the 7B arm of that run | 32 | 254 | 52 | replays failing: 7 of 254 timed out, and the period before held none | 0.31 |

The seconds are each whole command's, starting `uv` included, on this Mac (M1, 8 GB).

## What it agrees with

- **The five leases it flags are the five jobs that run lost**, as the run's [`lost.json`](../job-loop-plain/lost.json)
  lists them: three in the plain arm and two in the fixed. The laptop slept past their leases. Nothing else in either
  ledger needs attention.
- **Every committed replay and decision has its receipt beside its ledger, with the digest the ledger committed:**
  1,063 replays and 73 decisions. The 7B ledger's two committed reads are not checked: a read's answer is not kept as a
  file.
- **The decisions per pinned model are the model run's:** 21 for the 1.5B and 52 for the 7B, as its page's table gives
  them. The 1.5B's p50 and p95 are its page's, 5.2 s and 6.4 s. For the 7B, both give a p95 of 30.3 s. The page's
  median of 24.2 s is the mean of the 26th and 27th of 52 decisions. The report's p50 of 24.1 s is the 26th, because
  the report takes percentiles by nearest rank.
- **Each arm's runs carry the policy hash and the pinned model that the run's `jobs.json` records** for that arm.

## What it found that the pages did not say

- **Each lost job had run its replay.** The receipt of the replay its lease ended on is on disk beside the ledger: 310
  receipt files for 307 commits in the plain ledger, and 274 for 272 in the fixed. The ledger refused to commit them,
  because the lease had expired.
- **The 7B arm's seven timed-out replays** are two each for parse_it and scikit-hep and one for fissa, which its page
  names, and one each for wcraas_common and ljson, which it does not mention. The rule flags them because the period
  before held no replays. On a ledger in daily use, the comparison would be with the day before.

## What this does not show

- These ledgers come from development runs on one machine, not from a deployment. The report has not run from a timer
  over days of real use.
- The thresholds for failing replays (at least 3 more than the period before, and at least twice its share) are a first
  choice. No data has tuned them.
- What the report names as not measured (CPU time, refused decisions, repeated tool calls, the verifier's
  disagreement, deliveries refused before they were stored) is not measured here either.

## Files

- `plain.json`, `fixed.json`, `1.5b.json`, `7b.json`: each report as `ow report --json` wrote it, unchanged.
- `tests/unit/ledger/test_report_results.py` checks the reports against `lost.json`, `jobs.json` and the model run's
  table.
