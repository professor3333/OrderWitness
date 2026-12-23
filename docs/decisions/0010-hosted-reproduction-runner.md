# ADR 0010: A hand-started GitHub-hosted runner reproduces the published evidence

- **Status:** Accepted; amended 2026-12-15 (a weekly scheduled run)
- **Date:** 2026-12-07

## Context

Every published verdict was produced on one development machine (macOS, arm64). Before v1, a second, clean machine
must reproduce the evidence with the same verdicts, including a partial one. `make reproduce` does that from
nothing but this repository, and the development machine rehearsed it (`results/reproduction/`). A rehearsal on the
same machine cannot rule out a dependence on its caches, images or architecture.

No second computer is available. A GitHub-hosted runner is one: a fresh x86_64 Linux virtual machine for each job,
discarded afterwards, on hardware unrelated to the development machine. It is free for a public repository.

The CI rules forbid exactly what reproduction needs. `ci` never downloads upstream projects and never runs
third-party test code, because it runs on every push and pull request.

## Decision

**A separate workflow, `reproduce.yml`, started by hand.** `ci.yml` is unchanged and keeps its rules.
- **Trigger:** `workflow_dispatch` only. It never runs on push, pull request or a schedule.
- **Privileges:** `contents: read`, no secrets, checkout without persisted credentials, actions pinned by commit.
- **What it runs:** `python -m orderwitness.reproduce`, the same code as `make reproduce`. Upstream sources are
  downloaded at their pinned revisions and refused unless the archive and tree digests match the recipes. Their
  tests run only inside the guest containers, which are offline and read-only, as on the development machine.
- **What it keeps:** an artifact with `summary.json` and the replay reports, retained for 90 days, plus the result
  table in the job summary. Neither holds upstream source. The downloaded sources and images are discarded with the
  runner.
- **Traceability:** when `reproduce` runs on GitHub Actions, `summary.json` also records the run URL, the commit and
  the runner image version (`hosted_run`).

A run is published under `results/reproduction/` as the summary the run wrote, unchanged.

## What a run shows, and what it does not

- **It shows** that the published verdicts reproduce on a machine that shares nothing with the development machine
  except this repository: no caches, no images, a different operating system and a different architecture. It is
  the first native amd64 run of the parse_it and identixone-python recipes.
- **It is not an outside reviewer.** The run is started from the owner's account, from the owner's repository. It
  is labelled "GitHub-hosted runner", never "independent reviewer".
- **It trusts GitHub's runner image**, which changes over time. The summary names the image version.

## Consequences

- The second-machine gate can be met without a second computer, as often as needed.
- Workflow logs are public for a public repository. They show the progress lines and the result table. Test output
  from the guests is not printed. A failed image build or a container that cannot start adds the last lines of the
  engine's error message.
- A run needs network access to GitHub, PyPI and Docker Hub. A deleted package or a changed upstream archive makes
  it fail, which is a real finding about the recipes, not a fault in the runner.

## Alternatives considered

- **Reproduce inside `ci` on every push.** Rejected: it would download and run third-party code on pull requests,
  which the CI rules forbid, and slow every change.
- **A scheduled run.** Not now. It would catch upstream drift between releases, but nobody would be reviewing the
  results. It can be added later; the CI rules allow a scheduled workflow that uses no secrets.
- **Rent a cloud machine.** Rejected for now: it costs money and needs credentials, for the same evidence.
- **Ask an outside person to run `make reproduce`.** Still the most independent option, and welcome when someone is
  available. The guide in `docs/operations/second-machine.md` is written for them.

## Amendments

**2026-12-15: a weekly scheduled run.** `reproduce.yml` now also runs every Monday at 06:17 UTC, on `main`. The
alternative above was set aside because nobody would review the results. Three things changed that:
- **A failure is seen.** A failed scheduled run notifies the owner, and the README's badge for the workflow turns
  red.
- **A run is cheap.** The seven runs so far took two to four minutes each.
- **Upstream drift is real.** Screening found three of seventy repositories gone, and a recipe depends on its upstream
  archive and its packages staying available. A weekly run notices one that disappears within a week, rather than at
  the next hand-started run.

Nothing else changes. A scheduled run uses the same privileges, runs the same code, keeps the same artifact for 90
days, and runs only the code already on `main`, never a pull request. Scheduled runs are not committed. A run is still
published under `results/reproduction/` when the published evidence changes. GitHub disables a public repository's
scheduled workflows after 60 days without activity.

**2026-12-23: the run ends with `ow doctor`.** The blueprint's deploy check is that `uv sync --frozen` and `ow doctor`
succeed on a clean install, and the hosted runner is the clean install this project has
([ADR 0048](0048-doctor.md)). After the replays, `ow doctor` checks the engine and the guests' seccomp profile, and
runs its canary in two of the images the run built: identixone-python's, the oldest guest Python (3.6), and
parse_it's. A failed check fails the run. Its table goes on the summary page and `doctor.json` into the artifact,
which holds only the checks. A unit test requires every image the step names to be one the run builds. A runner that
runs the engine as root, or has less than the blueprint's 16 GiB of memory, is a warning and does not fail the run.
