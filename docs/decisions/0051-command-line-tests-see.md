# ADR 0051: Tests do not see the recorder on their command line

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

The recorder is a pytest plugin, so its options are on pytest's command line, and so in `sys.argv`. A test that lets
`argparse` read `sys.argv` passes under plain `pytest` and fails with the recorder added: `unrecognized arguments: -p
ow_recorder --ow-events=...`. Recording a CI job could turn a green suite red.

Replays have the same fault with every option the runner passes. At screening position 103 (ADR 0008), both recorded
polluters call `parse_args()`, so each failed even alone and the outcome was `invalid_run`.

## Decision

**While recording, the recorder removes its own options from `sys.argv`:** `-p ow_recorder` and each `--ow-` option
with its value. The job's own arguments stay, because its tests saw them before. It does so before any `conftest.py` of
the project loads, so code that reads the command line at import is covered. pytest has taken its own copy by then.

**A replay can show tests a bare command line:** the program name and nothing else. `RunnerConfig.bare_command_line`
asks for it, and `ow capture` and fetched deliveries set it on every incident they make. `ow collect` always uses it.

**Incidents made before this replay as they did.** The field is left out when false, so their digests are unchanged, and
a replay without it leaves `sys.argv` alone. A text search of the 86 repositories behind the published and locked
incidents found code that reads the command line in 27, not all of it reached by a replay. Changing those replays would
mean confirming the incidents again, and the locked evaluation set (ADR 0023) must not change before the comparison.

## Consequences

- Adding the recorder to a CI job no longer changes what the job's tests read from `sys.argv`.
- **The job's own arguments are not recorded.** They can hold paths and secrets, and pytest's options are not the
  incident's to keep. A test that depends on them can behave differently in a replay, and confirming the incident shows
  it.
- **Other views of the command line still show the options:** `sys.orig_argv`, the operating system's process list,
  and pytest's own `config.invocation_params`.
- Position 103's outcome stays as recorded.

## Alternatives considered

- **Pass the options in environment variables.** Rejected. Tests can read those too, and environment variables are
  the very state OrderWitness studies.
- **Record the job's arguments and repeat them in replays.** Rejected for the reason above, and because a replay runs a
  chosen order in chosen files, so the arguments could not be the same.
- **A bare command line in every replay.** Rejected for incidents that exist, as above.
