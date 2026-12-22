# Rollback rehearsal

[ADR 0039](../../docs/decisions/0039-rolling-back-a-release.md) says a rollback reinstalls the previous release from
its checked assets, that ledgers only move forward, and that the rehearsal must show six things. It was committed at
`b079779` and pushed at 09:00:09Z on 2026-12-22. The rehearsal then ran from a clean worktree of that commit, from
09:00:39Z to 09:01:53Z, against release 0.5.0. Every item held, on the first and only run.

| # | Declared | Observed |
|---|---|---|
| 1 | The 0.5.0 wheel matches the release's `SHA256SUMS` and installs in its own environment | matched; installed in 0.57 s, reporting `ow 0.5.0` |
| 2 | This commit runs the parse_it job to its mechanism claim, in a schema 6 ledger | `env:TEST_ENV` claimed after 5 replays; ledger at schema 6 |
| 3 | 0.5.0, given that ledger, refuses it by its schema, runs nothing, and leaves the files as they were | exit 2 in 0.41 s: `unsupported ledger schema 6; this build reads 1`; the ledger file's SHA-256 is unchanged |
| 4 | 0.5.0 makes the same claim in a new ledger | the same polluter, victim, handle and claim level, the same policy hash and the same 6 steps apart from replay times; 5 replays, in a schema 1 ledger |
| 5 | 0.5.0 replays three published bundles to their signed verdicts | parse_it claim `mechanism_supported`, parse_it control `order_witness_only` (the partial verdict), config-better claim `mechanism_supported`; all 15 arm outcomes of each as signed |
| 6 | Rolling forward, this commit replays its job from the record, with the same steps | the same run, submission and steps; 0 replays paid, 5 answered from the record; the ledger file byte for byte the same |

## Time per step

| Step | Seconds |
|---|---:|
| Download the wheel and `SHA256SUMS` | 1.68 |
| Make an environment and install the wheel | 0.67 |
| Report both versions | 2.02 |
| This commit runs the job | 9.81 |
| 0.5.0 is given the schema 6 ledger, and refuses it | 0.41 |
| 0.5.0 runs the job in a new ledger | 6.40 |
| 0.5.0 replays the parse_it claim | 16.64 |
| 0.5.0 replays the parse_it control | 18.13 |
| 0.5.0 replays the config-better claim | 18.05 |
| This commit replays its job from the ledger | 0.49 |
| **Total** | **74.30** |

Going back takes under 3 seconds: the download, the install and the refusal. Most of the rest is checking that the
older release still works, and each bundle replay is 15 fresh containers. The first container of the run took 2.3 s
and later ones about 0.5 to 1.1 s, as cold starts on this machine usually do.

## What to know when reading this

- **Both builds call themselves `ow 0.5.0`.** The version is bumped only when a release is cut, so "this commit"
  means `b079779`, 89 commits after the 0.5.0 tag, not a release. The ledger schema moved from 1 to 6 in those
  commits, which is the change a rollback has to survive.
- **The replays ran in images rebuilt from the recipes**, not the image IDs the verifier signed in (`same_image` is
  false), as `make reproduce` and the hosted reproductions do. The bundles pin the projects' sources by tree digest,
  and those matched.
- **The machine:** an M1 on battery, lid open, under `caffeinate -i`, with a 1-minute load of 4.99 at the start and
  6.59 at the end. One container of an unrelated project was running.
- **Tried before the declaration:** downloading and checking the 0.5.0 wheel, installing it, and giving it an empty
  schema 6 ledger, once each in a scratch directory. ADR 0039 says so. No job or replay ran before it.

## Files

- [`rehearsal.json`](rehearsal.json): the record, as the script wrote it, with each step's exit status and time, the
  ledgers' schemas, row counts and file digests, and the claims and replay verdicts.
- [`commands.txt`](commands.txt): each command, with local paths replaced by `$MAIN`, `$WORKTREE` and `$OUT`.
- `current-job.json`, `previous-job.json` and `forward-job.json`: the three job reports.
- `<bundle>.replay.json`: 0.5.0's full replay report for each bundle.

`tests/unit/test_published_results.py` checks every row of the first table against these files.
