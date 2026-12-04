# ADR 0004: Polluter search is order-preserving delta debugging with a budget

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

A captured CI order can hold dozens of tests before the victim. Until now the user had to name the polluter, and
`ow witness` and `ow verify` only checked that guess. The tool should find the polluter itself, with a bounded
number of replays.

This search is also the deterministic baseline any adaptive or model-driven policy must beat at the same
budget.

Two properties of test orders rule out naive methods:
- **Cleaners.** A later test can undo the pollution, so removing tests can make a failure *appear*. That breaks the
  monotonicity plain bisection assumes.
- **Interactions.** A failure can need several earlier tests together, so neither half of a split reproduces.

## Decision

`search_polluter` and `ow search` work as follows:

- **Opening probes.** Replay the captured order once. If it does not fail with the target signature, stop with
  `not_reproducible`. Then replay the victim alone. If it does not pass, stop with `victim_fails_alone`.
- **Narrowing.** Narrow the predecessors with order-preserving delta debugging (`narrow`):
  1. try each contiguous chunk on its own;
  2. then each complement;
  3. when neither reproduces, double the granularity;
  4. after a success, return to coarse chunks.

  The remaining tests always keep their original relative order, and the victim always runs last.
- **Budget and cache.** Every distinct candidate costs one fresh replay from a single budget, 24 executions by
  default, the opening probes included. Repeated candidates are answered from a cache, so they are never
  double-charged.
- **Search oracle.** A probe reproduces only when the victim fails with the target signature. Predecessor failures
  are ignored during search, because a subset can contain other order-dependent tests. Timeouts, drift and order
  mismatches still make a probe invalid, and an invalid probe never counts as reproducing.
- **Outcomes.**
  - `polluter_found`: one remaining test;
  - `interaction`: several tests, all needed;
  - `budget_exhausted`: the smallest reproducing prefix found so far.

  Finishing within budget means the result is 1-minimal: removing any single remaining test stops the failure.
- **Exploration, not evidence.** Each probe is a single run. A found polluter is a candidate until `ow witness`
  confirms it with three fresh trials per arm. `ow search` prints that command.

## Consequences

- With a single polluter the search needs roughly logarithmically many replays. On four real incidents of 14 tests
  it used 7 or 8 of its 24.
- A 1-minimal result is not necessarily the globally shortest failing prefix. With several independent polluters,
  the search reports one of them.
- Interactions are reported but not explained. Naming the shared state is still `ow verify`'s job, which today
  supports one polluter per finding.
- A flaky single probe can mislead the search. The confirmation step exists because of that.

## Alternatives considered

- **Plain bisection.** Rejected: a cleaner in one half or an interaction across halves makes it fail or loop.
- **One test at a time.** Correct for a single polluter, but it costs one replay per predecessor, and it cannot see
  interactions.
- **Rank candidates by static analysis or history before splitting.** A planned improvement (milestone 3) that
  should reduce probes further. It has to beat this baseline at the same budget.
- **Let a model choose the next probe.** Out of scope until the deterministic baseline and its evaluation exist.
