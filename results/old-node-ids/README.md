# Three projects with old test names, before and after

[ACTUAL RESULT, 2026-12-29, exploratory] pytest before 4.0 names a method of a plain class `Class::()::method`, and the
dataset has `Class::method`, so three screened projects' pairs were "not collected".
[ADR 0053](../../docs/decisions/0053-one-form-of-node-id.md) made the recorder use the newer form everywhere. This page
repeats the attempts.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
the positions keep their recorded outcomes. The incidents are not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## One of the three now reproduces

The same source revisions and the same images as in screening, with the code at `effd4dd`. Victims and polluters were
tried in the protocol's order: at most three victims, and at most three polluters for each.

| # | Project | pytest | Outcome | Why |
|--:|:--|:--|:--|:--|
| 48 | `willvousden/ptemcee` | 3.8.0 | order passes | both pairs reproduce, but a longer order passes each time |
| 107 | `ljvmiranda921/pyswarms` | 3.7.1 | **confirmed** | all three victims, at the first attempt |
| 135 | `michaelpb/stowage` | 3.1.2 | order passes | both pairs reproduce, but a longer order passes each time |

ptemcee and pyswarms were built for amd64. stowage was first blocked by `--rootdir`, and reached its test names only in
[the repeat with an old pytest](../old-pytest/README.md). Each confirmation is in [`confirmations/`](confirmations/), and
every pair's outcome is in [`attempts.json`](attempts.json).

## One pyswarms incident as a job

The [incident](pyswarms.incident.json) drafted for the first victim ran with the fixed policy and no model
([report](pyswarms.job.json)). In 9 replays it found the polluter the incident was drafted with. The observation named
no changed attribute, so the job claims **the pair only** and leaves the cause open. The verifier was not asked.

## Limits

Three projects, chosen by the limit that blocked them, say nothing about how often such projects reproduce.
