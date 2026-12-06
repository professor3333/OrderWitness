# ADR 0009: Tests can run in a writable scratch copy while the source stays read-only

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

Replays mount the project read-only (ADR 0002), so a test that writes into its working directory fails. Real test
suites do write there. Screening hit it at position 1 (ADR 0008): scikit-hep's victim saves a file into the current
directory and fails alone with `OSError`, before any polluter matters. The blueprint asks for both properties: mount
the source read-only, and give each run a bounded scratch overlay.

## Decision

**A second workspace, recorded in the incident.** `RunnerConfig.workspace` is either:
- `read_only`, as every replay ran so far: the tests run in the read-only source mount;
- `scratch_copy`: the tests run in a writable copy of the source.

Replays must reproduce the environment exactly, so the workspace belongs to the incident. The confirm, search,
witness and verify commands, the independent verifier, and offline replay all build their runners from it.
`ow-curate draft --scratch-copy` records it in the incident it writes.

**How the copy is made.**
- *Container.* A short prologue copies the read-only source mount into the run's size-limited `/tmp` tmpfs, makes
  the copy writable, unsets the `PWD` and `OLDPWD` that `cd` exports, and runs pytest there with the copy as its
  root. The source mount stays read-only, the copy counts against the existing 512 MiB scratch limit, and it
  disappears with the container.
- *Local runner.* The copy goes into the run's temporary directory, resolved, because pytest names nodes relative
  to the real root.

**Nothing published changes.** The default (`read_only`) is left out of serialization, so manifests and candidate
digests made before the field are byte-identical, and every published signed verdict still verifies. A test checks
that no published incident gains a key.

## Consequences

- Tests that write into their working directory can be replayed without making the source writable. Tests show the
  source tree digest unchanged after a scratch-copy run.
- Both workspaces give the same node IDs and target signatures for the fixture pair. The environment a test sees is
  identical too: compared variable by variable, only `HOSTNAME` differs, and it differs between any two containers.
- **Copying costs time and scratch space** on every run, in proportion to the project's size. A project larger than
  the scratch limit cannot use the scratch copy.
- **A test may also write outside its working directory,** for example into a parent directory or an absolute path.
  Those writes still fail, because the root filesystem is read-only. That is intended.
- **Earlier incidents stay `read_only`.** Switching an existing incident to `scratch_copy` makes it a new incident,
  with a new digest, that must be confirmed again.

## Alternatives considered

- **Make the source mount writable.** Rejected: a replay could change the very tree it is evidence about, and later
  trials would run against altered source.
- **An overlay filesystem mount.** Equivalent in effect, but overlay mounts inside rootless containers need extra
  privileges or engine support. A copy into the existing tmpfs needs neither.
- **Always use a scratch copy.** Rejected for now: every published incident and verdict was made read-only, and a
  default change would silently alter how they replay. New incidents can opt in.
