# Six projects with an old pytest, before and after `--rootdir`

[ACTUAL RESULT, 2026-12-29, exploratory] Six screened projects pin a pytest from 3.0.3 to 3.4.2. In screening none of
their tests collected, because the runner passes `--rootdir` and pytest has that option only since 3.5.
[ADR 0052](../../docs/decisions/0052-pytest-before-rootdir.md) lets the recorder add it. This page repeats the attempts.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
the six positions keep their recorded outcomes. These incidents are not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## Three of the six now reproduce

The same source revisions and the same images as in screening, with the code at `e598716`. Victims and polluters were
tried in the protocol's order: at most three victims, and at most three polluters for each. Every replay ran in a
scratch copy. Position 5 was screened without one, before scratch copies existed.

| # | Project | pytest | Outcome | Why |
|--:|:--|:--|:--|:--|
| 5 | `mtik00/yamicache` | 3.2.1 | order passes | all four pairs reproduce, but a longer order passes each time |
| 63 | `eukaryote/uberdict` | 3.1.3 | **confirmed** | all three victims |
| 77 | `nMustaki/debinterface` | 3.0.3 | **confirmed** | its one victim |
| 93 | `dmarkey/aiopylimit` | 3.4.2 | invalid run | both polluters fail alone; the tests connect to a Redis server, and guests are offline |
| 135 | `michaelpb/stowage` | 3.1.2 | pair not collected | this pytest names the tests `Tests::()::name`, not the recorded `Tests::name` |
| 152 | `h2non/pook` | 3.0.7 | **confirmed** | its one victim, with the first polluter; built for amd64 |

Each confirmation is 3 passes of the victim alone and 3 target failures after a reconstructed order, at the first
attempt. They are in [`confirmations/`](confirmations/), and every pair's outcome is in [`attempts.json`](attempts.json).

stowage ran later the same day, once the recorder used one form of name. Its pairs reproduce, but the longer orders pass
([results](../old-node-ids/README.md)).

## One incident of each as a job

With the fixed policy and no model. Each job's polluter is one the dataset records for that victim.

| Project | Replays | Claimed | The verifier's verdict |
|:--|--:|:--|:--|
| debinterface | 10 | `attr:project.test.test_hostapd:DEFAULT_CONFIG` | **mechanism supported** (seed 1849264040) |
| pook | 9 | `attr:pook.api:_engine.mocks` | order witness only (seed 456295299) |
| uberdict | 9 | the pair only: the observation named no attribute | not asked |

- **debinterface:** all 15 outcomes held. The changed value is a dictionary that the test module's own tests share.
- **pook: the transfer could not be tested.** Restoring the list of mocks rescued the victim 3 times of 3, but all
  three transfers were invalid (`donor_invalid`), so they neither support nor refute the claim. pook documents that list
  as holding its own `Mock` objects, and a handle carries only plain data
  ([ADR 0011](../../docs/decisions/0011-module-attribute-handles.md)). The verdict keeps the pair and leaves the cause
  open.
- **uberdict:** the polluter removes the package from `sys.modules` and imports it again, which is not state that a
  handle can name.

## Limits

- Three projects, chosen by the limit that blocked them. This says nothing about how often a project with an old pytest
  reproduces.
- The verifier ran under the controller's own operating-system account
  ([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Check it

```bash
for project in debinterface pook; do
  uv run ow check --verdict results/old-pytest/signed/$project.verdict.json \
    --candidate results/old-pytest/signed/$project.candidate.json \
    --public-key results/signed/verifier.pub
done
```

The images were built from the hash-locked dependencies in [`screening/attempts`](../screening/attempts/).
