# ADR 0053: The recorder names a test the same way under every pytest

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

pytest before 4.0 names a method of a plain class `file.py::Class::()::method`. Since 4.0 the name is
`file.py::Class::method`. The dataset has only the newer form, so under an older pytest a recorded pair was "not
collected", although both tests were there. Screening met this at positions 48 (pytest 3.8) and 107 (3.7.1), and
position 135 (3.1.2) got as far once [ADR 0052](0052-pytest-before-rootdir.md) let it run.

An incident recorded under one pytest should also name its tests as people write them: older versions accept
`Class::method` on their command line, and leave out the `()` in the names they print.

## Decision

**The recorder uses the newer form everywhere.** Under pytest before 4.0 it removes each `::()` from the names it
reports, and matches the names in an order, an intervention and an observation the same way. A test's parameters, from
the first `[` on, are left as they are.

Two tests cannot get the same name this way: `()` stands for the one instance between a class and its methods.

## Consequences

- A pair from the dataset runs under its recorded name with pytest 3.0 to 3.10.
- **No published incident changes.** None holds the older form, in the benchmark or in the locked set, checked by
  search. Under pytest 4.0 and later nothing is rewritten.
- An incident that someone captured with an earlier release, under such a pytest and with tests in plain classes, holds
  the older form. Its replays now stop as drifted, before any test runs. Capture the failure again.
- Screening outcomes stay as recorded. The [repeated attempts](../../results/old-node-ids/README.md) are a
  secondary analysis.

## Alternatives considered

- **Translate the names in the drafting tool.** Rejected. Captured incidents would keep the older form, and every
  comparison of an order would need to know the pytest version.
- **Accept both forms.** Rejected. One test would have two names, and an incident's digest would depend on which was
  used.
