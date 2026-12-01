# OrderWitness

**A CI tool for explaining order-dependent pytest failures.** When a test fails in CI but passes when you rerun it
alone, OrderWitness finds the earlier test that changed its behavior, then runs controlled experiments to show which
piece of shared state made the difference.

> **Status: early development.** The repository is being built milestone by milestone (see
> [Roadmap](#roadmap)). Only what is listed under "Works today" exists. Everything else is design, not a feature.

## The problem

A test goes red in CI. Someone reruns it on its own and it passes. The information needed to explain the failure was
in the process that ran *before* the test, and a green retry throws it away. Engineers then rebuild the environment,
bisect the test order by hand and read fixtures until something looks suspicious.

## The approach

Given one failed serial pytest shard on an exact revision, OrderWitness aims to deliver a small evidence bundle that
a maintainer can replay offline:

1. **Order witness.** The victim test passes alone (3/3 fresh processes) and fails after a specific earlier test,
   the polluter (3/3), with the same failure signature: phase, exception type and location.
2. **Mechanism check.** For a named piece of shared state (for example one environment variable):
   - **restore** the state before the victim, and it passes;
   - run a **sham** restore of an unrelated value, and it still fails;
   - **transfer** only that value into a clean victim process, and it fails the same way.

A claim is only as strong as the experiments behind it. If the mechanism check doesn't hold, the report keeps the
verified test pair and leaves the cause empty. An independent verifier, separate from the component that proposes
explanations, decides which claims the evidence supports. No source code is ever edited.

## Scope

| Supported (planned) | Not supported |
|---|---|
| Serial pytest runs on Linux, with the actual failing order captured | Parallel-worker races, external services |
| One preceding polluter per finding | Multi-test interactions (reported as unresolved) |
| Process environment variables, then simple module-level values | Arbitrary object state |
| Reviewed repositories, offline replays in disposable environments | Untrusted pull requests |

## Works today

- **Recorder.** A dependency-free pytest plugin that runs inside the project under test. It records the order pytest
  actually ran, every phase outcome and a normalized signature for each failure: phase, exception type and the
  innermost failing line inside the project. It can also enforce an exact order and refuses to run anything else.
  Tested under Python 3.8 with pytest 4.6 and 6.2, and Python 3.12 with pytest 9.
- **Isolated container runner.** Replays an exact node order in a fresh, locked-down container: no network, read-only
  source and root filesystem, an unprivileged user with every capability dropped, CPU, memory and process limits, and
  only an explicit environment. Containers are killed on timeout and always removed. Tests run inside the guest
  verify each of these boundaries. See [ADR 0002](docs/decisions/0002-container-isolation-for-replays.md), including
  its known gaps.
- **Local runner.** Runs the same exact order in a fresh local pytest process with a fixed environment, for trusted
  projects. It cleans up every process the run started, caps captured output, and returns a typed receipt.
- **Incident checks.**
  - `ow confirm` replays the victim alone and the incident's full captured order, three fresh trials each in a
    seeded order. It reports whether the incident reproduces.
  - `ow witness` does the same for a suspected polluter and the victim. It reports whether the polluter reproducibly
    turns a passing victim into the incident's failure.
  - `ow collect` lists a project's tests in pytest's natural order without running them.
  - Incidents can declare the non-secret environment variables a project's CI set. Credential-like and reserved
    names are rejected.

## First result

[ACTUAL RESULT] The order-dependent pair that iPFlakies records in `naorlivne/parse_it` was replayed in its full
repository, inside isolated containers. The victim passed alone 3/3. A reconstructed 14-test failing order failed
with the target signature 3/3. Polluter-then-victim failed with it 3/3, while an unrelated predecessor was not a
witness. The mechanism arms are not implemented yet. See the [case study](docs/case-studies/parse_it.md) for the
environment, the two environment-fidelity findings, and how to reproduce it.

> `ow witness` makes you choose how replays run: `--container IMAGE` for isolation, or `--unsandboxed-local` to run
> tests with your own user, files and network (trusted projects only). It refuses to start without one.

### Example

An incident manifest names the repository, revision, captured order, victim and the failure to explain:

Build a guest image once (this step uses the network; replays never do):

```bash
docker build -f images/guest/Containerfile --build-arg LOCK=py312-pytest9.2.txt \
  -t orderwitness-guest:py312-pytest9.2 tests/guests
```

Then check whether a suspected polluter is an order witness for the incident:

```bash
ow witness --project path/to/project --incident incident.json \
  --polluter test_settings.py::test_enables_feature_flag \
  --container orderwitness-guest:py312-pytest9.2 --json report.json
```

```text
order witness: ESTABLISHED
  polluter: test_settings.py::test_enables_feature_flag
  victim:   test_settings.py::test_feature_flag_defaults_off
  target:   call builtins.AssertionError at test_settings.py:16
  victim alone:      pass pass pass
  polluter, victim:  target_fail target_fail target_fail
  seed: 301
  runner: container sha256:…
```

Exit status is `0` when the witness is established, `1` when it is not, `2` when the input is rejected and `3` when
the replay infrastructure fails. This output
comes from the synthetic fixture project in `tests/fixtures/projects/env_polluter`.

## Roadmap

| Milestone | Goal | Status |
|---|---|---|
| 0 · Validate | Reproduce real order-dependent pairs in full-repository environments | In progress: parse_it reproduced (1 of 2 repositories) |
| 1 · Vertical slice | Record actual order, replay a pair, verify one environment-variable mechanism end to end | In progress: recorder, runner and order witness done |
| 2 · Runtime and retrieval | Durable job ledger, budgets, crash recovery, code index | Planned |
| 3 · Diagnostic intelligence | Ranked search baseline, hypothesis-driven probes | Planned |
| 4 · Reliability and security | Isolation, offline execution, redaction, signed manifests | In progress: container isolation done |
| 5 · Controlled evaluation | Paired comparison against strong deterministic baselines | Planned |
| 6 · Production integration | GitHub check, webhook intake, backup and restore | Planned |
| 7 · Release | Clean-machine reproduction, documentation, demo | Planned |

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync                 # create the virtual environment from uv.lock
uv run pytest           # run the test suite
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy             # type-check (strict)
```

Tests need no API keys and no model weights. Container tests build the guest image and skip when no container
engine is running; CI requires one. Design decisions are recorded in
[`docs/decisions/`](docs/decisions/).

## License

[Apache-2.0](LICENSE)
