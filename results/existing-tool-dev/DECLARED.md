# Declared before the run: the existing tool on the development incidents

Written 2026-12-21, before the run. [ADR 0025](../../docs/decisions/0025-comparison-arms.md) says each arm is checked on
development incidents before the locked set's run is declared. This is that check for the existing tool,
detect-test-pollution.

## What runs

- **`ow existing-tool` once on each of the 37 development incidents** of the [plain search check](../job-loop-plain/README.md),
  in alphabetical order, at the commit of this file, from a clean worktree. None is in the
  [locked set](../../benchmark/locked/README.md). One `ow collect` on the image comes before each run, as before each job.
- **When it names a polluter, `ow witness` checks the pair:** the victim alone 3 times and after the named test 3 times,
  with the default seed.
- **Already seen:** an unpublished trial of the same code on six of them. On parse_it, terrascan, chuda, wcraas_common and
  sqs-polling the tool named the fixed policy's polluter and `ow witness` established the pair. On clashogram it was not
  run. They run again here, and only this run is published.

## What is expected

1. **Not run on the 10 incidents on Python 3.6,** because no release declares it: clashogram, engfmt, identixone (3),
   limitediterables, ljson, multiindex, myr-base and pydbvolve.
2. **It breaks on l293d (pytest 3.5.0) and metcli (pytest 4.1.1) before it names a test.** In those versions the hook
   `pytest_terminal_summary` takes no `config`, which the guests' own pytest shows. So the plugin that collects the tool's
   results cannot be registered, its results file is never written, and the tool ends with `FileNotFoundError` after one
   pytest run.
3. **On the other 25 it names a polluter, and `ow witness` establishes the pair.**

There is no expectation on whether it names the fixed policy's polluter where an order has several, or on its pytest runs
and time. Those are reported.

## What decides

Whether the arm is ready for the locked set. It is ready if every outcome is a declared one, or comes from a documented
limit of the tool. It is not ready if an outcome comes from our harness, such as a node ID that differs from the captured
one, or a write to the read-only source that a replay would not make. Then the harness is fixed, and the whole check runs
again at a newly declared commit.

## Faults

- The tool's own errors and time limits are results. No run is repeated for them.
- A run that ends because the container engine or the host stopped is run once more, and both are reported.
