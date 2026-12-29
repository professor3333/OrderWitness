# Two projects that look up their own version, before and after

[ACTUAL RESULT, 2026-12-29, exploratory] h5nav and instabrade ask for their own installed version when they are imported.
The guest never installs the project, so in screening none of their tests collected.
[ADR 0054](../../docs/decisions/0054-the-projects-own-metadata.md) lets an incident name the project's own packages, and
replays show them as installed. This page repeats the attempts.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
the positions keep their recorded outcomes. The incidents are not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## Both now reproduce

The same source revisions and the same images as in screening, with the code at `6c45876`. Victims and polluters were
tried in the protocol's order: at most three victims, and at most three polluters for each. Every replay ran in a
scratch copy.

| # | Project | Shown as installed | Tests collected | Outcome |
|--:|:--|:--|--:|:--|
| 72 | `clapeyre/h5nav` | `h5nav==0.1.6`, from its `setup.py` | 21 | **confirmed** for two of three victims |
| 127 | `levi-rs/instabrade` | `instabrade==0.0.7`, the release tag on this revision | 23 | **confirmed** for both victims |

Each confirmation is 3 passes of the victim alone and 3 target failures after a reconstructed order, at the first
attempt. They are in [`confirmations/`](confirmations/), and every pair's outcome is in [`attempts.json`](attempts.json).
For h5nav's third victim no order could be drafted: other tests kept failing in it after three redraws.

## One incident of each as a job

With the fixed policy and no model. Each job found the polluter its incident was drafted with, and claims **the pair
only**, because the observation named no changed attribute. The verifier was not asked.

| Project | Replays | What the polluter leaves behind, read from its source afterwards |
|:--|--:|:--|
| h5nav ([job](h5nav.job.json)) | 8 | a dataset deleted from a file on disk that the module's tests share |
| instabrade ([job](instabrade.job.json)) | 9 | a property replaced with a mock on the class itself |

Neither is plain data in a module attribute, so no handle can hold it
([ADR 0011](../../docs/decisions/0011-module-attribute-handles.md)). The last column is a reading of the code, not a
tested cause.

## Limits

- Two projects, chosen by the limit that blocked them, say nothing about how often such projects reproduce.
- A person stated both versions. In a recorded run the recorder finds them; tests cover that, not these projects.
