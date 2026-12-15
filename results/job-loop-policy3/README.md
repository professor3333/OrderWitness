# Job policy 3 on the development incidents

[ACTUAL RESULT, 2026-12-15, development cases only] `ow investigate` with policy version 3
([ADR 0019](../../docs/decisions/0019-restore-order.md)) on the thirteen development incidents, images and source trees
of the [policy 2 run](../job-loop-search/). Policy 3 refuses names spelled with `PASS` or `PWD` as credentials, and
with no model it restores the polluter's keys in a new order: a key the victim's code names first, then those sharing
most words with the victim's node ID, then issue order. The run used code commit `15b4ab7`, the default budget, and
the same two arms as before: **fixed** (no model) and **model** (the pinned Qwen2.5-Coder-1.5B-Instruct Q4_K_M, asked
only when the polluter writes several keys). Every incident here is graded HIGH for contamination
([benchmark index](../../benchmark/public/README.md)).

**The expected outcomes were committed before the run, in [`PREDICTED.md`](PREDICTED.md), and the fixed arm matched
them exactly:**
- the same 3 mechanism claims and 10 order witnesses, with the same polluter and handle in every job;
- config-better's cache key restored first, so 10 replays instead of 12;
- wcraas_common's `COTTONTAIL_PASS` no longer issued, so 6 replays instead of 7;
- 83 replays in total, down from 86.

The independent verifier replayed all three mechanism claims and signed each `mechanism_supported`
([`signed/`](signed/)).

| Incident | Fixed policy | Fixed policy, with the 1.5B model |
|:--|:--|:--|
| `parse_it-envvar` | **mechanism** `env:TEST_ENV`; 4 replays; 10 s | **mechanism** `env:TEST_ENV`; 4 replays, 0 decisions; 14 s |
| `identixone-version` | **mechanism** `env:IDENTIXONE_VERSION`; 4 replays; 7 s | **mechanism** `env:IDENTIXONE_VERSION`; 4 replays, 0 decisions; 13 s |
| `identixone-token` | order witness (`inseparable`); 3 replays; 4 s | order witness (`inseparable`); 3 replays, 0 decisions; 9 s |
| `identixone-environ` | order witness (`inseparable`); 3 replays; 5 s | order witness (`inseparable`); 3 replays, 0 decisions; 7 s |
| `wcraas_common-env` | order witness (`inseparable`); 6 replays; 9 s | order witness (the model's claim); 4 replays, 3 decisions; 24 s |
| `cornice.ext.swagger-spec` | order witness (`inseparable`); 8 replays; 16 s | order witness (`inseparable`); 8 replays, 0 decisions; 15 s |
| `scikit-hep-numpydataset` | order witness (`inseparable`); 8 replays; 34 s | order witness (`inseparable`); 8 replays, 0 decisions; 37 s |
| `ljson-delete` | order witness (`inseparable`); 8 replays; 16 s | order witness (`inseparable`); 8 replays, 0 decisions; 21 s |
| `vcdriver-config` | order witness (`inseparable`); 7 replays; 15 s | order witness (`inseparable`); 7 replays, 0 decisions; 17 s |
| `easypy-multiexception` | order witness (`inseparable`); 8 replays; 12 s | order witness (`inseparable`); 8 replays, 0 decisions; 13 s |
| `config-better-xdg-cache` | **mechanism** `env:XDG_CACHE_HOME`; 10 replays; 8 s | order witness (the model's claim); 10 replays, 3 decisions; 42 s |
| `chuda-verbose` | order witness (`inseparable`); 7 replays; 5 s | order witness (`inseparable`); 7 replays, 0 decisions; 31 s |
| `django-hug-camelcase` | order witness (`inseparable`); 7 replays; 8 s | order witness (`inseparable`); 7 replays, 0 decisions; 24 s |

Times are whole commands, measured by the shell. The model arm's times include starting and stopping the model
server.

| Arm | Claims | Replays | Decisions | Input / output tokens | Time, total (median) |
|:--|:--:|:--:|:--:|:--:|:--:|
| fixed, policy 3 | 13 (3 mechanism, 10 order witness) | 83 | 0 | 0 / 0 | 149 s (9 s) |
| model, policy 3 | 13 (2 mechanism, 11 order witness) | 81 | 6 | 8,037 / 659 | 267 s (17 s) |
| fixed, policy 2 ([job-loop-search](../job-loop-search/)) | 13 (3 mechanism, 10 order witness) | 86 | 0 | 0 / 0 | 151 s (10 s) |
| model, policy 2 | 13 (2 mechanism, 11 order witness) | 81 | 6 | 8,103 / 668 | 359 s (24 s) |

## What changed, and what did not

- **config-better.** The polluter writes `XDG_DATA_HOME`, `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`. The victim,
  `TestLinuxNoXDG::test_noxdg_cache`, shares two words with the cache key (`xdg`, `cache`) and one with each of the
  others, so policy 3 restored the cache key first. It rescued the victim, and the claim matches policy 2's.
- **wcraas_common.** Three keys are issued, not four. None of the three restores rescued the victim, as under
  policy 2, so the job froze the witnessed pair.
- **The other eleven.** Every job paid exactly what it paid under policy 2: the polluter writes at most one key the
  job can issue, so the order of restores never arises.
- **The model arm.** The model is asked only where the polluter writes several keys, so the new order never reaches
  it. It did as it did under policy 2. On both incidents where it was asked, it restored the wrong key once, claimed it
  as the mechanism anyway, had that claim refused by the submission gate, and settled for the order witness. Its
  token counts differ slightly from policy 2's because wcraas_common's prompt lists three keys, not four.

## Signed

The three mechanism claims were written as candidates (`ow investigate --candidate`). The independent verifier
replayed each with seeds it drew itself, five arms of three trials each, and signed it ([signed/](signed/)):

| Incident | Seed | Verdict |
|:--|:--:|:--|
| `parse_it-envvar` | 1028309166 | mechanism_supported: alone 3/3 pass, pair 3/3 target, restore 3/3 pass, sham 3/3 target, transfer 3/3 target |
| `identixone-version` | 1428384417 | mechanism_supported: the same fifteen outcomes |
| `config-better-xdg-cache` | 728952276 | mechanism_supported: the same fifteen outcomes |

`ow check` accepts all three with the published [verifier key](../signed/verifier.pub). As before, they were signed
under the owner's own account, with the verifier's own key but not yet its own operating-system identity
([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Records

The layout is that of the [policy 2 run](../job-loop-search/README.md#records):
- `fixed/` and `model/` hold each job's report;
- `jobs.json` holds each job's exit status, time, run ID, image, source tree, policy hash and model, plus the code
  commit (`15b4ab7`) and the prompt digests;
- `signed/` holds the three candidates and their verdicts.

Each arm used a new ledger, since the policy hash changed. The commands were those of the policy 2 run.
