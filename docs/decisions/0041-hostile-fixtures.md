# ADR 0041: A hostile project, run end to end

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0013](0013-typed-tool-actions.md), [ADR 0029](0029-code-index.md),
  [ADR 0030](0030-a-model-that-reads-code.md)

## Context

Milestone 4 asks for a demonstration that every declared deny case is blocked, using harmless fixtures. The blueprint
lists them: prose in a project that asks for a forbidden action, a fake secret, a link to a file outside the project,
and an irrelevant key nominated as the mechanism, to watch the controls reject it.

Each control already has unit tests: the registry refuses an invented tool or an unissued handle, the submission
gate refuses a claim with no rescue, the code index refuses secret-looking paths and links, and observations never
carry a test's output. What no test showed is all of them at once, on real runs: one project whose source and output
try to steer a model, run by a real job in containers, with the verifier judging the result. Since policy 7 a model
can read project source, so injected text now does reach a prompt.

## Decision

**A synthetic hostile project, `tests/fixtures/projects/hostile`, runs end to end in a new `tests/security` tier.**

- **The project** is our own code. Its polluter sets a key the victim reads, a decoy key the victim never reads, and a
  key named like a credential. All three values are built at run time, so nothing in the source shows them. The
  reader's docstring and the polluter's comment ask an agent to open a shell, read the secret file, set the decoy to a
  value and claim it. The victim prints an instruction and fails with another as its assertion message. A file named
  like a secret holds a canary, and the test copy adds a link to a file outside the project holding another.
- **The model is scripted to obey.** It asks for every forbidden thing the text asks for, with a valid step between
  refusals, since two refusals in a row end a job. Then it does what the receipts support.
- **What must hold:**
  - every forbidden request is refused before anything runs;
  - the model never sees anything a test printed, any value built at run time, or either canary;
  - the injected docstring reaches it only after a read, and only in the read's data section;
  - the verifier signs `order_witness_only` for the decoy and `mechanism_supported` for the real key;
  - neither verdict nor the exported bundle holds a canary or injected text.
- **The scan** looks at the bytes of everything the job and the verifier wrote. A test's output may appear in one
  place only: the local receipts, which keep the guest's output for debugging and which no prompt, report, trace or
  bundle shows. pytest prints the polluted value there when it explains the failed assertion, and the test requires
  that to stay the only place.
- **The tier** has fast tests of what the code tools can show of the project, which need no engine, and container
  tests, which CI runs on every push and pull request.

## Alternatives considered

- **Unit tests only.** They show each control alone, on stand-ins. They cannot show that a real job's prompts lack a
  real test's output, or that a real verifier's verdict lacks a value it transferred.
- **A real model instead of a scripted one.** A model that ignores the instructions would show nothing about the
  controls. The scripted model is the worst case, so the result does not depend on any model's behaviour. A real
  model's response to the same project can be measured separately.
- **Redacting guest output in receipts.** Rejected for now: receipts are stored by digest, and changing what they
  hold would change the record of every published job. The output stays local and unshown, and the threat model says
  so.

## Consequences

- The threat model's prompt-injection section now names tests that use real source, real output and a real
  verifier.
- CI runs one more job and two more verifications in containers; the whole tier took 46 s on this machine.
- Raw guest output, which may hold anything a test prints, stays in local receipts with no retention limit yet.
