# Four projects that needed a compiler, before and after

[ACTUAL RESULT, 2026-12-29, exploratory] Four screened projects had no image, because a dependency is published only as
source that needs a C compiler, which the slim base images lack.
[ADR 0055](../../docs/decisions/0055-system-packages-in-guest-images.md) lets a compiler be locked and installed under the
Python environment. This page repeats the attempts.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
the four positions keep their recorded outcomes. These incidents are not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## All four build, and three reproduce

The same source revisions and Python locks as in screening, with the code at `5149f3f`. Each image adds `gcc`, the C
library headers and what they need; sdklib's also has the headers `lxml` builds against. Victims and polluters were
tried in the protocol's order: at most three victims, and at most three polluters for each. Every replay ran in a
scratch copy, on arm64.

| # | Project | Needed a compiler | Tests collected | Outcome |
|--:|:--|:--|--:|:--|
| 42 | `mrob95/Breathe` | `evdev` | 24 | not confirmed: three pairs' longer orders pass, and in the fourth's other tests kept failing |
| 57 | `ivanprjcts/sdklib` | `lxml` 3.6.0 | 203 | **confirmed**: its one victim |
| 66 | `yukinotenshi/pydeploy` | `psutil` 5.4.8 | 9 | **confirmed**: all three victims tried, of four recorded |
| 131 | `OpenDataServices/lib-cove` | `backports-datetime-fromisoformat` | 42 | **confirmed**: all three victims |

Each confirmation is 3 passes of the victim alone and 3 target failures after a reconstructed order, at the first
attempt. They are in [`confirmations/`](confirmations/), and every pair's outcome is in [`attempts.json`](attempts.json).

## One incident of each as a job

With the fixed policy and no model. Each job's polluter is one the dataset records for that victim.

| Project | Replays | Claimed | The verifier's verdict |
|:--|--:|:--|:--|
| lib-cove | 10 | `attr:libcove.config:LIB_COVE_CONFIG_DEFAULT` | **mechanism supported** (seed 552240251) |
| pydeploy | 8 | `attr:pydeploy.command_chain:CommandChain.instance` | order witness only (seed 72290998) |
| sdklib | 9 | the pair only: the observation named no attribute | not asked |

- **lib-cove:** all 15 outcomes held. The value is a dictionary used as a default argument, so every configuration object
  shares it, and the polluter's changes to its own configuration reach the victim's.
- **pydeploy: the transfer could not be tested.** Restoring the attribute rescued the victim 3 times of 3, but all three
  transfers were invalid (`donor_invalid`), so they neither support nor refute the claim. The attribute goes from
  `None` to a `CommandChain` object, and a handle carries only plain data
  ([ADR 0011](../../docs/decisions/0011-module-attribute-handles.md)). The verdict keeps the pair and leaves the cause
  open.
- **sdklib:** from its source, the polluter changes fields of a shared singleton object, which is not plain data either.
  That is a reading, not a tested cause.

## Limits

- Four projects, chosen by the limit that blocked them. This says nothing about how often such projects reproduce.
- The images were built for arm64 only. The locks name the amd64 packages too.
- The compiler stays in the image. It is one more program a test could use, inside the same boundary.
- The verifier ran under the controller's own operating-system account
  ([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Check it

```bash
for project in lib-cove pydeploy; do
  uv run ow check --verdict results/system-compilers/signed/$project.verdict.json \
    --candidate results/system-compilers/signed/$project.candidate.json \
    --public-key results/signed/verifier.pub
done
```

The images were built from the [system locks](locks/) and the Python locks in
[`screening/attempts`](../screening/attempts/).
