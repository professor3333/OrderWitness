# ADR 0050: An incident names the project directories its run imported from

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

The guest image holds a project's dependencies, never the project. Replays import the project from its mounted source,
and only the root of that source is on the import path. A project that keeps its package under `src/` therefore cannot
be replayed: every test module fails to collect with `ModuleNotFoundError`. Screening met this at position 102
(ADR 0008), and the layout is common, so a new user's project could meet it at once.

The project's own CI makes such a package importable in one of two ways: an editable install, whose `.pth` file adds
`src/` to the import path, or `PYTHONPATH=src`. Projects cannot declare `PYTHONPATH` in an incident's environment,
because the runner sets it to load the recorder.

## Decision

**An incident can name source roots.** `RunnerConfig.source_roots` lists up to eight directories inside the project, in
order. Both runners put them on `PYTHONPATH`, after the recorder, so nothing in a project can replace the recorder. In a
scratch copy (ADR 0009) they point into the copy. Each must be a plain relative path: no `..`, no absolute path and no
`:`, which would add an entry of its own.

**The recorder reports them, so a captured run needs no option.** It reads the import path when it is loaded. pytest
loads `-p` plugins before conftest files and before its own `pythonpath` setting, so at that moment the path holds only
what the interpreter started with. The recorder names the directories inside the project, and leaves out:
- the root itself, which every replay has;
- its own directory, for a job that keeps the recorder in the checkout;
- an interpreter or virtualenv inside the project, and any `site-packages`.

What pytest adds later is not reported, because pytest adds it again in every replay. `ow capture` and fetched
deliveries copy the list into the incident. Checked with real editable installs from setuptools, hatchling and
uv_build: each run recorded `src`, started as `pytest` or as `python -m pytest`.

**Without an incident, a person says it.** `ow collect`, `ow-curate draft` and `ow-curate control` take
`--source-root DIR`. A root that is not a directory in the project is an input error, before anything runs.

**Nothing published changes.** An empty list is left out of an incident and of a receipt, so every earlier digest and
signed verdict is the same. Screening outcomes stay as recorded: position 102 failed under the rules and the runner of
its time.

## Consequences

- A `src/` project goes from a recorded red run to a signed verdict and an offline replay with no extra step. A
  container test runs that path on a fixture project.
- **The install must be editable.** A regular install copies the package into `site-packages`, so the run imports the
  copy and names no source root. The guide says so.
- **A package that reads its own installed metadata still fails** (positions 72 and 127), because nothing is installed.
- **The order on the path can differ.** An editable install's directory comes after the standard library and
  `site-packages`, while a source root comes before both. A module in `src/` with the name of an installed or standard
  module would be imported in the replay and not in the run. Confirming the incident shows it, as a different failure
  or none.
- An older release refuses an incident or stream that names source roots, because it does not know the field.

## Amendment, 2026-12-28: tried on a real project

ColonyScanalyser, position 102, was repeated with `--source-root src` and nothing else changed. It collected 459 tests
instead of none, all six recorded pairs tried confirmed, and a job's claim about a class attribute under `src/` was
signed as mechanism supported ([results](../../results/source-roots/README.md)).

## Alternatives considered

- **Install the project in the guest.** Rejected. A build backend is code that runs at install time, and the
  source mount is read-only. It would also tie an image to one commit, while images are approved per dependency set.
- **Always add `src/` when it exists.** Rejected. A replay would then differ from a run that did not import from
  there, and published incidents whose projects have a `src/` would silently change.
- **Let a project declare `PYTHONPATH`.** Rejected. It could name paths outside the project and come before the
  recorder.
