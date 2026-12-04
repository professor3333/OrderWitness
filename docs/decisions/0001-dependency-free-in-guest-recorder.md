# ADR 0001: The in-guest recorder is a dependency-free pytest plugin

- **Status:** Accepted
- **Date:** 2026-12-01

## Context

OrderWitness needs to know what pytest *actually* ran: the node order, the outcome of every phase and a normalized
signature of each failure. CI summaries, JUnit files and retry logs lose or reorder this information.

The code that records it has to run **inside the project under test**, using that project's interpreter and its
pinned pytest. The repositories in the evaluation corpus are historical snapshots, so that interpreter can be much
older than the controller's Python 3.12, with pytest releases going back several major versions. The controller, by
contrast, uses Pydantic v2 and modern typing throughout.

Anything placed on the guest's `PYTHONPATH` can also shadow the project's own modules. Raw values observed during a
test run must not leave the execution boundary either.

## Decision

The recorder is a single module, `ow_recorder.py`, that:

- imports only the standard library and pytest, never `orderwitness`;
- keeps Python 3.6-compatible syntax and relies only on pytest hooks available since 4.6, with a version-tolerant
  shim where an attribute changed (`rootpath` versus `rootdir`);
- lives alone in its own directory, which is the only path added to the guest's `PYTHONPATH`;
- is inert unless `--ow-events=PATH` is given, and writes plain JSON lines with contiguous sequence numbers;
- emits only a SHA-256 of each failure message, never the message itself.

The controller parses the stream into its strict schemas. Contract tests enforce the import and grammar rules.
Integration tests validate the emitted failure signatures against the controller's `FailureSignature` model, so the
two sides cannot drift apart unnoticed.

Options are always passed as single tokens (`--ow-events=PATH`, `--ow-order=PATH`) together with an explicit
`--rootdir`. pytest determines its root directory before `-p` plugins register their options, so a separate path
argument is mistaken for a test path and shifts every node ID. An early test run hit exactly this.

## Consequences

- One recorder serves every supported project interpreter without installing anything into the guest.
- The recorder can't reuse the controller's validation code. Event shapes are duplicated across the boundary and
  kept honest by tests rather than by shared types.
- Old-style typing and string annotations in this one file, exempted from the modernizing lint rules.
- Compatibility with old interpreters is asserted by grammar checks today. A CI job that runs the recorder tests
  under an old Python and pytest is still needed for full confidence.

## Alternatives considered

- **Install the full `orderwitness` package in the guest.** Rejected: it would pull Pydantic and Python 3.12
  requirements into historical environments, and widen what test code can import.
- **Parse JUnit XML or pytest's terminal output.** Rejected: neither reliably records per-phase outcomes, the exact
  executed order, or the innermost project frame of a failure.
- **Pass node IDs as positional arguments and trust pytest's order.** Rejected: other plugins can reorder items,
  and missing IDs would not be reported as drift.

## Update (2026-12-01)

The open consequence above is closed. The required `ci` job now re-runs every suite that spawns fixture projects
under two old guests, Python 3.8 with pytest 6.2.5 and with pytest 4.6.11, as well as the default Python 3.12 with
pytest 9. The guest environments are hash-locked in `tests/guests/`. No recorder change was needed to pass. Python
3.6 and 3.7 syntax compatibility is still asserted by the grammar check only.

## Update (2026-12-04)

The recorder has now run under **Python 3.6.15 with pytest 5.2.1**, the identixone-python guest's own environment,
without any change. It collected 65 tests, recorded a full natural-order run, and applied and captured state
interventions for all five mechanism arms. Python 3.6 therefore holds in practice, not only by the grammar check.
CI still covers 3.6 by grammar only, because its guest interpreters come from uv, which cannot install 3.6.
