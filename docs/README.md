# Documentation

What each document is for. Start with the [README](../README.md), which shows the experiment the rest rests on; the
measured evidence is in [`results/`](../results/README.md).

## Understand it

- [Architecture](architecture.md): the three processes, the boundaries between them, and what each component
  guarantees.
- [Evaluation](evaluation.md): each of the blueprint's acceptance gates, set against what was measured.
- [Project status in detail](status.md): each milestone, item by item, with the result behind it.
- [Threat model](threat-model.md): what can go wrong when OrderWitness runs other people's tests and lets a model
  choose actions, what stops each threat, and the test that shows it.
- [Model card](model_card.md): the job loop's decision models, how they are pinned, and what they did.
- [Dataset card](dataset_card.md): the benchmark incidents, where they come from, how they were screened and split,
  and their licenses.

## See it work

- [parse_it](case-studies/parse_it.md) and [identixone-python](case-studies/identixone-python.md): an incident in its
  full repository, step by step, from the order witness to a signed mechanism.
- [ljson](case-studies/ljson.md): a mechanism the verifier rejected.
- [wcraas_common](case-studies/wcraas_common.md): a partial verdict.

## Run it

- [Command reference](commands.md): every subcommand of `ow`, `ow-verifier` and `ow-curate`, with its options and
  exit status.
- Guides, in [`operations/`](operations/):
  - [Reproducing the published evidence on a second machine](operations/second-machine.md)
  - [Running the verifier under its own account](operations/verifier-account.md)
  - [Receiving webhook deliveries from a GitHub App](operations/github-app.md)
  - [Recording a project's CI run](operations/recording-ci.md)
  - [Running replays in a disposable VM](operations/disposable-vm.md)
  - [Tracing a job](operations/tracing.md)
  - [The daily operating report](operations/daily-report.md)
  - [Rolling back a release](operations/rollback.md)

## Why it is built this way

[Design decisions](decisions/README.md): every decision record, grouped by area, from the in-guest recorder to the
paired analysis. A decision is never rewritten: a later change is a dated amendment, or a new record that names the
one it builds on.

## Figures

[`assets/`](assets/) holds the figures of the README and these pages. Those that show measured numbers are drawn from
the committed records, and a test fails while a drawing differs from what the records say:

- `render_figures.py` draws the five arms, the headline numbers, the steps of a job, the three processes and where the
  screened repositories went, each for GitHub's light and dark themes:
  `uv run python docs/assets/render_figures.py`.
- `record_demo.py` records the parse_it demo into `demo-parse-it.cast.json`, and `render_demo.py` draws
  `demo-parse-it.svg` from it.
- The banner and the parse_it case study's two terminal cards are drawn by hand.
