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

- Package skeleton and the `ow` command (`ow --version`).
- Continuous integration: lint, format, type-check and tests on every push and pull request.

## Roadmap

| Milestone | Goal | Status |
|---|---|---|
| 0 · Validate | Reproduce real order-dependent pairs in full-repository environments | In progress |
| 1 · Vertical slice | Record actual order, replay a pair, verify one environment-variable mechanism end to end | Planned |
| 2 · Runtime and retrieval | Durable job ledger, budgets, crash recovery, code index | Planned |
| 3 · Diagnostic intelligence | Ranked search baseline, hypothesis-driven probes | Planned |
| 4 · Reliability and security | Isolation, offline execution, redaction, signed manifests | Planned |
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

Tests need no network access, no API keys and no model weights.

## License

[Apache-2.0](LICENSE)
