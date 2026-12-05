# ADR 0003: A mechanism verdict rests on five controlled arms

- **Status:** Accepted
- **Date:** 2026-12-02

## Context

An order witness shows *which* earlier test breaks the victim. It does not show *why*. A polluter can change several
values, and naming one because the names match proves nothing. Before the report names a shared value, the value
has to pass experiments that could have disproved it.

The captured values are also sensitive. An environment key can hold anything, and nothing captured from a guest
should leak into reports, logs or a model's context.

## Decision

`verify_mechanism` and `ow verify` run five arms for a polluter P, a victim V, the incident's target signature and
one handle (today an environment key, `env:NAME`). Each arm gets three fresh trials, in a schedule shuffled by a
recorded seed:

| Arm | Replay | Expected |
|---|---|---|
| alone | V | pass |
| pair | P, V | target failure |
| restore | P, then the handle's pre-session state restored immediately before V's setup, V | pass |
| sham | P, then the same restore applied to an untouched placebo key, V | target failure |
| transfer | a fresh donor run of P captures the handle after P's teardown; a clean V gets only that state | target failure |

- **The intervention boundary** is in the guest. The recorder snapshots the handle when the session starts, before
  P runs, and applies interventions in a `tryfirst` `pytest_runtest_setup` hook for V, before V's fixtures. It
  captures in `pytest_runtest_logreport` after P's teardown. Setting the variable at process start would not be
  equivalent, because it would be visible during collection and imports.
- **The sham uses the identical code path** as restore, aimed at the predeclared key `OW_SHAM_PLACEBO`, so the two
  arms differ only in the key. The placebo must report no change. If it does change something, the trial is
  invalid (`sham_not_inert`).
- **Every transfer trial uses its own fresh donor.** A donor whose polluter does not pass cleanly, or that captures
  nothing, makes the trial invalid (`donor_invalid`). Reusing the pair trials as donors would make transfer evidence
  depend on other arms.
- **An intervention arm counts only when the recorder reports applying the intervention at V.** Otherwise the trial
  is invalid (`intervention_missing`), on top of all the existing invalid-evidence rules.
- **Verdict:** inconclusive if alone and pair do not separate; mechanism supported if restore, sham and transfer all
  hold; otherwise order witness only, with the cause left empty.
- **Values never leave memory.** Recorder events say only whether a state changed. A captured `HandleState` lives in
  controller memory, hides its value from `repr`, and is never attached to a receipt or report. The transfer file
  sits in a private scratch directory that is deleted after the run. Handle names that look like credentials are
  rejected.

## Consequences

- A full check costs 15 trials plus 3 donor runs, about 18 fresh processes or containers, roughly 10 to 15 seconds in
  containers for a small pair.
- Only environment keys are supported. Module-level scalars need their own adapter and evidence first.
- Transferring a single key cannot reproduce a failure that needs two channels. Such a case correctly ends as order
  witness only, which the `two_channels` fixture demonstrates.
- The verifier still runs under the controller's identity and does not sign its results. A separate verifier
  service with its own identity and signing remains a gap against the target design.
  *Update 2026-12-05: closed by [ADR 0005](0005-independent-signing-verifier.md). `ow-verifier` re-runs these arms
  with its own seed and signs the verdict; `ow verify` stays an unsigned exploration tool.*

## Alternatives considered

- **Name the key that the polluter's source writes.** Rejected: static matches cannot separate co-occurrence from
  sufficiency.
- **Capture inside the pair trial and pass the value in memory.** Sound, but it ties transfer evidence to the pair
  arm's trials. A fresh donor per transfer trial keeps the arms independent at the cost of three extra runs.
- **Restore without a sham.** Rejected: the restore hook itself, or timing it introduces, could rescue the victim.
  The sham rules that out.
