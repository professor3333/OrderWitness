# ADR 0008: Dataset candidates are screened in a pre-registered order, and every outcome is recorded

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

Two repositories were reproduced so far, both chosen by hand from examples the blueprint names. That says nothing
about how often a recorded order-dependent pair can be rebuilt and reproduced, which the blueprint lists as the
first unknown. It also leaves ranked search (ADR 0007) without incidents it was not developed on.

Screening invites selection bias. A curator who picks promising repositories, skips ones that fail to build, or
stops after a good run produces a yield that measures their choices rather than the data. The blueprint asks for:
- sampling across repositories before sampling more victims;
- every screened row recorded;
- invalid cases and exclusions published with reasons.

## Decision

**The order is drawn before anything is screened.**
- `ow-curate sample` verifies `Minimized.csv` against its published MD5 and applies the blueprint's filter (17,536
  rows → 12,441 → 563 victims in 158 repositories).
- It groups victims by repository, with every recorded polluter, and shuffles the repositories with a recorded
  seed.
- Deliberate exclusions are written into the sample with their reasons:
  - parse_it and identixone-python were screened by hand before sampling;
  - `efe/zula` is excluded automatically, because the published rows under that URL and revision belong to sixteen
    unrelated projects.

**Repositories are screened in that order, and none is skipped.** `ow-curate record` appends one record per
repository to a ledger and refuses gaps, reordering, or victims the dataset does not record there. Every record
states:
- the furthest stage reached: source unavailable, unsupported Python, build failed, collection failed, pair not
  collected, victim fails alone, pair passes, invalid run, no signature, not confirmed, or reproduced;
- the reason;
- the environment tried;
- each pair's outcome.

**The protocol is fixed before screening:**

| Rule | Choice |
|:--|:--|
| Seed | `20261206` |
| First batch | positions 0–9, in order |
| Victims per repository | the first three recorded victims, in sorted order |
| Polluters per victim | recorded polluters in sorted order, at most three, until one reproduces |
| Time per repository | about 45 minutes. A repository that does not build or collect by then is recorded with the reason, not debugged further |
| Interpreter | the newest Python 3 version the project declares (classifiers, tox, CI, `python_requires`), capped at 3.9, the newest release when iPFlakies ran. 3.8 when nothing is declared. One fallback to the oldest declared version if the build fails. Python 2 only projects are recorded as unsupported |
| pytest | the project's own pin if it has one, otherwise 7.0.1, the release current when the dataset was published |
| Dependencies | the project's declared install and test requirements, resolved with `uv pip compile --exclude-newer 2022-02-20` (the dataset's publication date) for Linux, hash-locked. Packages the tests never import are left out, with that recorded |
| Gate | a pair counts as **reproduced** only when its drafted incident passes `ow confirm`: the victim passes alone and the reconstructed order fails with the target, in every fresh trial |

`ow-curate draft` runs the candidate's tests only in containers: the projects are third-party code. The source
tree, the image and the dependency lock follow the existing recipe format, with no source redistributed.

## Consequences

- The yield is the number of reproduced repositories over the number screened, with every failure in the
  denominator.
- The rules choose the environment, so a repository that might reproduce under a hand-tuned environment can be
  recorded as failing. That is a bias towards understatement, and the records say what was tried.
- Ten repositories give a rough first estimate, not a precise rate. The ledger can be extended in the same order.
- Builds run on arm64 hardware. Old packages without arm64 wheels need a compiler that the slim images do not have.
  Such failures are recorded as such, and an amd64 rerun could change them.
- Reproduced incidents from this sample were not used to develop the ranked search, so they can serve as its first
  held-out cases. They are still public, graded HIGH contamination, and say nothing about a model.

## Alternatives considered

- **Pick the repositories most likely to build.** Rejected: the yield would measure the picking.
- **Screen every victim of a repository.** Rejected for the first batch: one large repository would dominate the
  effort and the counts. Sampling across repositories first is what the blueprint asks.
- **Tune each environment until it works.** Rejected: open-ended tuning makes the rate depend on effort. The
  time-box and fixed rules keep the effort comparable, and the records keep it visible.

## Amendments

Each amendment is dated, says when it took effect, and applies to every repository screened after it. Records made
before an amendment keep their outcome.

- **2026-12-06, from position 1: one amd64 retry.** If a guest cannot be built for arm64 because a dependency has
  no arm64 wheel and needs a compiler, one retry builds it for linux/amd64 under emulation. The record names the
  platform. The original environments were almost certainly x86_64. Position 0 was not affected; position 1 was the
  first to use it.
- **2026-12-06, from position 7: drafts replay their order.** `ow-curate draft` now replays the reconstructed order
  once. Unrelated tests that do not pass are dropped and the order is redrawn with the same seed, at most three
  times. If the order still does not fail with the target, the draft says so. Position 6 was recorded as not
  confirmed under the earlier drafting: a sampled unrelated test failed even alone, so no trial was clean. An
  unrelated test that cannot pass is not a plausible predecessor.

- **2026-12-06, from position 10: scratch copies.** Drafts run with `--scratch-copy`
  ([ADR 0009](0009-scratch-copy-workspace.md)), so tests that write into their working directory can run while the
  source stays read-only. Position 1 was recorded as victim fails alone for exactly that reason, and keeps its
  outcome.
- **2026-12-16, from position 80: a repeated repository is a duplicate.** Position 86 is
  `Parsely/serpextract` at the same revision as position 52; the dataset spells its URL once with a trailing slash,
  and the sample grouped the two spellings apart. It is the only repetition in the sample's 155 positions, which
  hold 154 distinct repositories. A position whose repository and revision repeat an earlier position's (URLs
  compared without case, trailing slash or `.git`) is recorded as `duplicate`, naming the earlier position. It is
  not screened again, and it is left out of the yield, so the denominator counts repositories, not spellings. The
  sample itself is unchanged. This was found while listing positions 80–89, before any of them was screened; no
  earlier record is affected.
- **2026-12-19, from position 130: a cut-short draft drops only tests that ran.** When a replay of the drawn order hit
  the time limit or crashed, the drafter dropped every sampled test after that point too, as if each had failed. It now
  drops the tests that ran and did not pass, and the one that was running. A test that was never reached showed
  nothing, so it stays in the draw. The flaw was found at position 41, while the negative controls of
  [ADR 0023](0023-locked-evaluation-set.md) were chosen
  ([#120](https://github.com/professor3333/OrderWitness/issues/120)). No draft at positions 110 to 129 was affected:
  their logs show at most two dropped tests each. The logs of earlier drafts were not kept, so it is not known whether
  others besides position 41 hit the limit. The rule can lower the yield: a slow test that used to be dropped unseen can
  now stay in the order, and an order of 15 seconds or more cannot confirm (see "Slow suites" below).

## Resolution notes

These are not rule changes. They record how the rules were carried out.

- **Build interpreter.** When a source distribution must be built to read its metadata, uv builds it with Python 3.8
  while resolving for the target version. The host's Python 3.12 cannot run 2022-era setuptools.
- **`atomicwrites`.** Every release before 1.4.1 was deleted from PyPI in July 2022, and pytest older than 5.4
  requires it. That one package may resolve up to 2022-07-09.
- **Locks are published with local path comments removed**, so `# via -r` lines name `requirements.in`.
- **`efe/zula`.** Its rows name sixteen unrelated projects in all, seven of them among the filtered victims. The
  sample's exclusion reason counts the seven.
- **Python 2 backports.** A pinned requirements file can carry backports such as `enum34`, `ipaddress` and
  `ordereddict`. When neither the tests nor the package import them, they are left out like any other unused
  package, and recorded. `enum34` would also break the standard library's `enum` on Python 3 (position 13).
- **Plugins that reorder tests,** such as `pytest-random-order`, are left out: the runner controls the order
  (position 14).
- **Variables the project's CI sets for its tests,** such as `TZ`, are passed with `ow-curate draft --env` and
  recorded in the incident (position 14).
- **Lock files count as the project's pins.** A `Pipfile.lock` that pins pytest sets the pytest version (position
  16).
- **Run timeouts.** Drafts of slow or emulated suites use a 60-second run timeout. Confirmations always use the
  default 15 seconds.
- **Timed-out confirmations.** A confirmation whose trials hit the replay limit is invalid evidence, not a negative
  outcome. It gets one clean retry, and the timed-out attempt is published next to the result.
- **Collection follows the project's CI.** When the CI runs one test directory, `ow-curate draft --path` limits
  collection to it, so unrelated tests are drawn from the suite the project itself runs. This was first used at
  position 21 and applies to 21, 24 and 26. Earlier drafts collected the whole tree.
- **A polluter that fails alone.** If the recorded polluter does not pass on its own, every pair run is invalid
  (`predecessor_not_clean`). The repository is recorded as an invalid run, and the environment is not tuned to make
  the polluter pass (position 24).
- **Lock headers.** uv's header comment names the local interpreter path. Published locks leave it out, as if
  compiled with `--no-header`; no requirement changes.
- **Freezes and other lock files.** A `requirements.txt` that pins every package is a lock, like a `Pipfile.lock`
  or `poetry.lock`: its pins are used for what the code and tests use, including its pytest pin (positions 30, 33,
  34, 36 and 39). A frozen package that is no longer on PyPI resolves like any unpinned one; at position 30 that
  was `atomicwrites`, under its existing exception.
- **An unversioned Python 3.** A CI matrix entry such as `3.x` names no version, so it counts as nothing declared:
  Python 3.8 (position 38, whose own tests run on Python 2.7).
- **Old pins against the cutoff.** A pin older than the cutoff can meet dependencies the cutoff resolves and fail:
  pytest 3.4.2 cannot start with attrs 21.4 (position 31), and a source distribution that needs a setuptools feature
  removed before the cutoff cannot be built (position 35). These are recorded as they fail. Pinning their
  dependencies back in time would be tuning.
- **More old pins.** At position 40 the pinned Jinja2 2.11.2 cannot import with MarkupSafe 2.1.0, released two
  days before the cutoff. It is recorded as it fails, like positions 31 and 35.
- **Pinned development requirements.** A requirements file that pins some of the install requirements, without
  being a full freeze, gives their versions (position 43). Install requirements it does not name resolve normally.
- **Conda environments are not locks.** pip cannot install a conda export. At position 41 it was also built for
  Windows, and CI did not use it.
- **A native library missing at run time.** When a dependency has no arm64 wheel and its source build installs
  but cannot load its native library (shapely without GEOS), the arm64 guest cannot run the tests. The amd64 retry
  applies as for a failed build (positions 41 and 45).
- **Old pytest node IDs.** pytest before 4.0 names class methods `Class::()::method`, while the recorded IDs use
  the newer form, so such a pair is not collected under its recorded name (position 48). Mapping between the two
  forms would need a change to the drafting tool.
- **Install requirements are installed even when only a script imports them.** At position 52, `ruamel.yaml` is in
  `install_requires` although only a maintenance script uses it. A first environment left it out by mistake; it
  was rebuilt with it before anything was recorded, and the outcome was the same in both (the recorded polluter
  fails alone).
- **`nightly` is not a version.** A CI entry such as Travis's `nightly` names no release, so the newest numbered
  version counts (position 51).
- **Slow suites.** A draft may use the 60-second limit, but confirmations keep 15 seconds. A suite whose
  reconstructed order runs for 15 seconds or more cannot confirm, even with the one retry (position 32), and a pair
  run over the draft limit is an invalid run (position 33).
- **A project's own package in its requirements.** A requirements file that names the project itself (its PyPI
  release) would install a copy that competes with the checkout under test, which the runner imports. It is left
  out and recorded (position 60).
- **An open Python range.** `python_requires >=3.7` with no other declaration names one version, 3.7, which counts as
  the newest declared. A conda `environment.yml` is not a lock, but the Python version it names is a declaration
  (position 67).
- **A pytest older than `--rootdir`.** The runner passes `--rootdir`, which pytest 3.1.3 rejects. A project pinning
  such a pytest is recorded as collection failed, like position 5 (position 63). pytest 3.5.0 accepts the option and
  runs with the recorder (position 68).
- **Optional test packages without a Linux wheel.** A package that the project's CI installs, but that no
  requirement file or `setup.py` names, and that the tests import only where its absence skips them, is left out
  and recorded when it publishes no Linux wheel at all: its build needs a compiler on either platform, and the tests
  run without it. This was decided before position 73 was built (`x86cpu`, which compilertools' Travis jobs install).
- **Backports of standard-library modules.** On Python 3, a backport such as `typing` is left out even when the
  package imports the module, since the import loads the standard library's own. At position 71, the backport's
  release at the cutoff declares Python older than 3.5, and pip refuses to install it.
- **A package that needs its own installed metadata.** The guest is built from the lock alone, and the runner tests
  the read-only checkout without installing it. A package that reads its installed distribution at import (here
  `pkg_resources.get_distribution`) cannot be collected, and is recorded as collection failed (position 72).
- **A lock that pins an incompatible pair.** When the project's own lock pins packages that cannot run together, the
  pins are used and the failure recorded, as for a pin against the cutoff: at position 74, `Pipfile.lock` pins
  pytest 3.4.0 with attrs 19.3.0, which removed an argument that pytest passes.
- **A development entry names its version.** A CI entry such as Travis's `3.7-dev` is a pre-release of 3.7, so it
  declares 3.7, which the guest gets as the released version (positions 48, 82, 84 and 88). Unlike `nightly`, it names
  a release.
- **A suite that needs the network to collect.** Guests have no network, by design. When a test module or
  `conftest.py` downloads data at import, collection fails, and the repository is recorded as collection failed
  (position 89). The network is never opened for it.
- **A recorded pair outside the CI's test directory.** The collection rule above chooses where unrelated tests are
  drawn from; it cannot exclude the recorded pair itself. When a recorded victim or polluter lies outside the
  directory the CI runs, the whole tree is collected, as the dataset's own runs evidently did. Decided before the
  draft at position 98, whose CI runs `tests` while every recorded victim is in `examples`.
- **A fork is its own repository.** The duplicate amendment covers one repository at one revision. A fork that the
  dataset lists under its own URL is screened like any other repository, and its record names the parent. If it
  yields an incident, that incident belongs to the parent's fault family when splits are assigned, so the two never
  sit in different splits. Decided before the draft at position 105, a fork of position 81's repository at a revision
  30 commits later.
- **A package that lives only under `src/`.** The guest does not install the project; it imports the package from the
  project's root, and `PYTHONPATH` is reserved by the runner, so a project cannot declare it. A package found only
  under `src/` is therefore not importable, and a collection that fails for that reason is recorded as a runner
  limit, like position 72's installed-metadata failure. A `src/` directory reached through a symlink at the root
  imports normally. Decided before the drafts at positions 102 and 103.
- **The guest's own patch release.** A lock is resolved for the patch release of the guest image, such as 3.6.15. Given
  `3.6`, uv resolves for 3.6.0, and a package that needs `>=3.6.2` falls back to a much older release that the guest
  would not have installed. Only position 119 is affected in the batch that begins at 110 (torch 1.5.1 or 1.10.2);
  the other eight locks are the same either way. Decided before the drafts at positions 110 to 119.
- **An import that came with a dependency.** When the tests import a package that no requirement names, because a
  declared dependency used to bring it, the package is resolved at the cutoff, like one that a freeze leaves out
  (position 106). At position 119, the tests import `numpy`, which torch stopped requiring before the cutoff. Decided
  before that position was drafted.
- **Versions a CI job installs.** When the CI installs exact versions for the Python version the rules choose, they are
  the project's pins for it. At position 113, the workflow installs pandas 1.0.1 and numpy 1.18.1 on Python 3.8.
  Decided before that position was drafted.
- **A revision that its repository no longer holds.** When the repository still exists but its history was rewritten,
  and the recorded revision can be fetched neither by its SHA nor from any branch or tag, the source is unavailable,
  like a deleted repository. No nearby revision stands in for it. At position 126, the history is one commit from
  December 2023.
- **Two locks that disagree.** When a project commits both a `Pipfile.lock` and a frozen `requirements.txt`, and they
  pin different versions, the `Pipfile.lock` is used: it is the environment the project's own tool installs for
  development, and it separates the packages the tests need from formatting tools. At position 123 they differ on
  pytest (5.3.2 or 5.2.2). Decided before that position was drafted.
- **A tox matrix over a dependency's versions.** When tox runs the chosen Python against several major versions of a
  dependency, the newest one it names is used, as for the Python version itself. At position 122, that is marshmallow
  3, not 2. Decided before that position was drafted.
- **A requirement with no release left before the cutoff.** When every release of a pinned requirement that predates
  the cutoff has been deleted from PyPI, nothing can stand in for it without crossing the cutoff. If neither the package
  nor its tests import it, it is left out and recorded, like any package the tests never import. Unlike `atomicwrites`,
  no exception is made, since nothing needs it to run. At position 132, that is `codecov`, a tool that only uploads
  coverage reports: its releases were removed in 2023, and the one restored was uploaded after the cutoff. Decided
  before that position was drafted.
- **A range that names only Python 3.** `python_requires >=3` names no minor version, so, like a `3.x` CI entry, it
  declares nothing on its own. A Dockerfile's base image is a declaration, like the Python version of a conda
  environment. At position 136, the two give the same answer: no version but the Dockerfile's `python:3.8.2` is
  declared, and 3.8 is also the version when nothing is. Decided before that position was drafted.
- **The first Python 3.9 guest.** The cap at 3.9 meets its first project at position 133, whose Travis entry `3.9-dev`
  declares 3.9. Its guest uses `python:3.9-slim` at its last release, 3.9.25, pinned by digest like the others, and its
  lock is resolved for 3.9.25. Decided before that position was drafted.
- **A package that only the tests import, which nothing declares.** The environment is what the project declares:
  install requirements, requirements files, locks, and the dependencies its CI or tox installs. A package that a test
  imports but no file names is left out and recorded, and a test that needs it fails, as it would in a fresh
  environment built from the project's files. At position 145, `scikit-learn` is imported only inside a helper in
  `pyradigm/tests/test_MultiDataset.py`, which the recorded pairs do not use. Decided before that position was drafted.
