# A real `src/` project, before and after source roots

[ACTUAL RESULT, 2026-12-28, exploratory] ColonyScanalyser keeps its package only under `src/`. At screening position
102 no test collected, because the guest never installs a project. [ADR 0050](../../docs/decisions/0050-source-roots.md)
added source roots to the incident and the runner. This page repeats the attempt with them.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
position 102 keeps its recorded outcome. The incident is not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## What changed, and what did not

The same source revision and the same image as in screening (`sha256:df6182db…`), with 0.13.0's code (`948360d`) and
one new option, `--source-root src`.

| | Screening, 2026-12-17 | With source roots |
|:--|:--|:--|
| Tests collected | 0, all 9 test modules failed to import | 459, no errors |
| Recorded pairs tried | 6, none could run | 6, **all confirmed at the first attempt** |

Each confirmation is 3 passes of the victim alone and 3 target failures after a reconstructed order of 13 earlier tests.
They are in [`confirmations/`](confirmations/), named by victim and polluter. Each order was drawn with seed 301, as in
screening.

## One pair as a job

The [incident](colonyscanalyser-test-init.incident.json) drafted for the first pair, run as a job with the fixed policy
and no model ([report](colonyscanalyser-test-init.job.json)):

- 8 replays: two references, four search steps, one observation and one restore.
- **Polluter:** `test_image[timestamp_image2-False]` in `tests/unit/test_image_file.py`. It is not the polluter the
  incident was drafted with, but one drawn as an unrelated test. The dataset records it as a polluter of this victim
  too.
- **Cause claimed:** `attr:colonyscanalyser.base:Unique.id_count`, a class attribute of a module under `src/`. It was
  the only attribute the observation named.

The independent verifier replayed the claim in 15 fresh containers with its own seed, 560878821, and signed
**mechanism supported** ([verdict](signed/colonyscanalyser-id-count.verdict.json)):

| Arm | 3 trials each |
|:--|:--|
| alone | pass |
| pair | target failure |
| restore `Unique.id_count` | pass |
| sham | target failure |
| transfer `Unique.id_count` | target failure |

## Then as a published bundle

Later the same day a [recipe](../../recipes/ColonyScanalyser/README.md) was added, and the incident confirmed again on
the image it builds. The claim was signed again there, beside a near-miss control declared first, `Unique._id`, which
ended as order witness only ([declaration](../signed/declared-colonyscanalyser.md), [verdicts](../signed/README.md)).
Both ship as [evidence bundles](../bundles/README.md), so `make reproduce` now replays a `src/` project too.

## Limits

- One project and one mechanism. This shows that source roots work on a real `src/`
  project, not how often they would.
- The verifier ran under the controller's own operating-system account
  ([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Check it

```bash
uv run ow check --verdict results/source-roots/signed/colonyscanalyser-id-count.verdict.json \
  --candidate results/source-roots/signed/colonyscanalyser-id-count.candidate.json \
  --public-key results/signed/verifier.pub
```

The image was built from the hash-locked dependencies in
[`attempts/102-ColonyScanalyser`](../screening/attempts/102-ColonyScanalyser/).
