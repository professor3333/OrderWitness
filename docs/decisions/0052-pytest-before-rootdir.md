# ADR 0052: The recorder gives `--rootdir` to a pytest that lacks it

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

Every node ID starts at pytest's root directory. Left to itself, pytest picks that directory from its arguments and the
ini files it finds, so the same test can get two names in two runs. The runner therefore names the root with
`--rootdir`.

pytest has that option only since 3.5. An older one stops with `unrecognized arguments` before it collects anything.
Screening met this six times (ADR 0008, positions 5, 63, 77, 93, 135 and 152), with pins from 3.0.3 to 3.4.2. Only
Python 3.5 and older blocked more projects.

## Decision

**Under pytest older than 3.5, the recorder adds the option itself.** It is loaded with `-p`, before pytest checks the
command line for unknown options, so the runner's command stays the same for every version.

**The option means what it means in pytest 3.5:** pytest looks for its ini file as before, and then the named directory
replaces the root. The recorder does this before any `conftest.py` loads. A directory that does not exist ends the run.

**A refusal ends with status 4 under every version.** The recorder refuses an order it cannot run exactly, and an
invalid intervention. It did so with `pytest.exit(returncode=4)`, but `returncode` exists only since pytest 3.9. Older
versions stopped with an internal error, status 3. No test ran then either, but the status was not the documented one.

**CI runs the guest suites with pytest 3.0.3**, the oldest version that a screened project pins, beside 4.6 and 6.2.

## Consequences

- Nothing changes under pytest 3.5 and later, except the status of a refusal from 3.5 to 3.8. Published incidents and
  verdicts replay as before.
- **Screening outcomes stay as recorded.** The six projects failed with the runner of their time, and the yield stays 71
  of 154. The [repeated attempts](../../results/old-pytest/README.md) are a secondary analysis.
- **Old node IDs keep their form.** pytest before 4.0 names a method of a plain class `Class::()::method`. The dataset
  has `Class::method`, so such a pair is still not collected (positions 48 and 107).
  [ADR 0053](0053-one-form-of-node-id.md) changed this later the same day.
- `ow existing-tool` does not use the recorder, so it still needs pytest 3.5.

## Alternatives considered

- **Leave the option out for old versions.** Rejected. The runner would have to know the version before the run, and
  the root would again depend on the arguments and ini files.
- **Compute node IDs in the recorder.** Rejected. pytest's own IDs are what a person passes to pytest to check a
  result.
