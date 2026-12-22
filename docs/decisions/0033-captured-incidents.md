# ADR 0033: Incidents captured from a project's own CI run

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0031](0031-webhook-intake.md), [ADR 0032](0032-webhook-listener.md)

## Context

The product starts from a red CI job: "a pinned recorder captures actual per-worker node order, phase, signature and
revision before retry", and an incident is "one failed serial pytest shard on an exact revision". Every incident so
far was reconstructed by a curator from a recorded pair (ADR 0008), and `Provenance.CAPTURED` has never been used.
Intake (ADRs 0031, 0032) now records which workflow run failed on which commit, but nothing turns that run into an
incident.

The recorder already writes what a capture needs when a project's CI runs pytest with `--ow-events`: the Python and
pytest versions, the hash seed, collection, and every phase of every test in the order it ran, each failure with its
normalized signature. It appends to its file, so a parallel run with one recorder per worker leaves several
`session_start` lines in one file, interleaved.

Confirmation replays the victim alone and the captured order, and a prefix trial counts only when every predecessor
passed all three phases.

## Decision

**`ow capture` turns one recorded CI run into at most one incident.** It reads the recorder's event stream, and the
repository and revision are given to it, never read from the stream: on intake they come from the signed delivery.
The incident's provenance is `captured`.

**The victim is the run's first failing test.** Its first failed phase gives the signature, and the order is every
test that ran before it, then the victim, in the order their setup ran. Tests after the victim cannot have influenced
it. A later failure always has a failed test before it, which no replay counts as evidence, so later failures are
reported and left out.

**The stream must show one serial session that finished.** These end the capture with a reason and no incident:

| Code | When |
|:--|:--|
| `missing_worker_order` | More than one `session_start`: a parallel run, whose per-worker order is lost in one file |
| `malformed_stream` | Not a valid recorder stream, or larger than 32 MiB |
| `incomplete` | No `session_finish`: the run was killed, so its last test's phases may be missing |
| `collection_error` | A module failed to collect; replays of the order would fail to collect too |
| `no_failure` | No test failed |
| `first_test` | The first failure is the first test that ran, so nothing ran before it |
| `no_signature` | The failure has no recordable signature to match a replay against |
| `predecessor_not_clean` | A test before the victim skipped, failed or did not run all three phases |
| `invalid_incident` | The values do not make a valid manifest, such as a pytest version the schema does not accept |

**A retry ends the captured order.** If a test runs a second time in the session, as a rerun plugin does after a
failure, everything from that repeat on ran after a retry. The first failure always comes before its own rerun, so
the victim and its order are unaffected; the repeat is counted in the summary.

**Nothing is relaxed to keep an incident.** A skipped predecessor makes the capture `predecessor_not_clean`, because
confirmation would not count the order. Removing it would change the actual order and make the incident
reconstructed. Whether a test skipped by a marker, before any fixture ran, may stay in a captured order is a separate
question with its own evidence.

The incident is written for `ow confirm`, `ow witness` and `ow investigate`, with no image digest: the image comes
from a reviewed recipe, as for every incident so far.

## Alternatives considered

- **One incident per failing test.** Every failure after the first has a failed predecessor, so its order would never
  confirm. Writing it would only move the refusal later.
- **Drop skipped and failed predecessors.** That makes a reconstructed order and labels it captured.
- **Read the revision from the stream or the artifact.** A project's CI writes both, so neither binds the incident to
  the commit GitHub reported. The delivery does.
- **Merge per-worker streams by time.** Workers interleave tests between processes; no merge gives the order one
  process ran, which is what a replay reproduces.

## Consequences

- A project's CI needs the recorder on its path and `--ow-events` on its pytest command, then uploads the stream when
  the job fails. The operations guide shows both, with the recorder file pinned by SHA-256.
- Suites that skip tests before their first failure, and parallel suites, get a reason and no incident. That is the
  scope the blueprint gives (serial pytest, one polluter), and the reason tells the owner what to change.
- Fetching the stream from a recorded delivery's workflow run comes next, and passes the delivery's repository and
  commit to the same capture.
