# The paired analysis, tried on development runs

[ACTUAL RESULT, 2026-12-23, development incidents] The analysis the locked comparison will use
([ADR 0049](../../docs/decisions/0049-paired-analysis.md), `ow compare`) was run on two published development runs,
before any policy runs on the [locked set](../../benchmark/locked/README.md). The run does two things. It shows what
the report gives, and it checks the code against figures the runs' own pages already state.

**This is not a result about the locked set, and it was not declared.** The incidents have all been seen, and the
margin (0.1) and seed (20261223) were chosen for this trial only. The locked run declares its own.

| Comparison | Positives (repositories) | Rates | Difference, 95% interval | Decision | Paired median: replays | runner s |
|:--|:--|:--|:--|:--|:--|:--|
| fixed against plain, [plain search](../job-loop-plain/README.md) | 37 (35) | 11/37 and 11/37 | +0.000 [+0.000, +0.000] | no worthwhile benefit | +0 [−1, +0] | +0.0 [−0.4, +0.4] |
| 7B against fixed, [policy 6](../job-loop-policy6/README.md) | 8 (8) | 3/8 and 3/8 | +0.000 [+0.000, +0.000] | no worthwhile benefit | +0 [+0, +2] | +24.2 [+16.9, +49.3] |
| 1.5B against fixed, policy 6 | 8 (8) | 0/8 and 3/8 | −0.375 [−0.750, −0.125] | no worthwhile benefit | −1.5 [−3.5, +0] | −1.1 [−4.3, +1.4] |

Each comparison is in its own file: [`fixed-against-plain.json`](development/fixed-against-plain.json),
[`7b-against-fixed.json`](development/7b-against-fixed.json) and
[`1.5b-against-fixed.json`](development/1.5b-against-fixed.json). Each holds both arms' counts, the discordant
table, each repository's results and the estimate without each repository.

## What it shows

- **Fixed and plain agree on every incident:** the same 11 supported mechanisms, a refused claim each on ljson (on
  different handles) and the same 25 order witnesses. So every resample gives 0, and the interval is a point. Their totals are the ones the
  plain-search page reports: 283 and 326 replays, 277.1 and 262.5 runner seconds. The 37 incidents come from 35
  repositories, because identixone-python has three, and the bootstrap draws those three together.
- **The 7B's replays were slower, not more numerous.** It made the fixed policy's three claims, with 82 charged
  replays against 80. One of the 82 never started its guest, and the policy 6 page counts the 81 that returned a
  receipt. The runner time per incident was a median 24.2 s longer, and the interval excludes 0. Those seconds are the
  replays' own durations, without the model's thinking time. They grew because the model's memory slowed the replays
  beside it ([#127](https://github.com/professor3333/OrderWitness/issues/127)). So #127 must be settled before the
  locked run: the 7B's arm would otherwise pay for the host it runs on.
- **The 1.5B's interval lies below 0:** none of its claims was supported. With nothing supported, its cost per
  supported mechanism is reported as undefined, not as a number.

## What it does not show

- **Eight incidents give a coarse interval.** Each resample's estimate is a multiple of 1/8. No difference at all is
  the only reason the 7B's interval is a point.
- **These are the published records, not every attempt.** On the plain search, five jobs lost to host sleep were run
  again in a fresh ledger, as that run declared, and the table holds the reruns. Their first attempts are in that run's
  `lost.json`. The locked run's declaration must say how a lost attempt counts.
- **A claim is judged by a published verdict.** These runs signed only claims that no earlier verdict covered. So the
  table takes each mechanism claim's verdict from a signed verdict whose candidate is exactly the job's: the pair,
  handle, image and source tree. The locked run will verify each claim within the run.

## How each table was made

[`build.py`](development/build.py) makes one row from each job of the named arms. It takes the job's report,
the incident's repository from `benchmark/public`, the replays the job was charged, and the replays' durations from
its steps. A mechanism claim takes the verdict of the published signed verdict for exactly its candidate. If that
verdict is missing, or if several verdicts disagree, the build stops. A test rechecks every row against its job and
its verdict's signature, and recomputes each comparison from its table.

```bash
uv run python results/paired-analysis/development/build.py results/job-loop-plain fixed plain \
  --out results/paired-analysis/development/plain-search.outcomes.json
uv run ow compare --outcomes results/paired-analysis/development/plain-search.outcomes.json \
  --treatment fixed --control plain --margin 0.1 --seed 20261223
```
