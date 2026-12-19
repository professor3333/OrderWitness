# ADR 0023: The locked evaluation set

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

The blueprint compares policies on a set that none of them was developed on: at least 24 real positives from 8 or more
repositories, and 12 labelled negative controls. Until now neither part existed.

- **Positives.** Screening has left 25 reproduced incidents that no policy has run on
  ([screening results](../../results/screening/README.md)). One, Verifone, had its two tests read during screening.
- **Negative controls.** There are none. Every published incident is a real order-dependent failure, so nothing yet
  shows what a job does when the reported failure is not one.

How the controls are chosen can decide what they show. So this rule is written, and pushed, before any control is run.

## Decision

### Positives

**All 24 held-out incidents that were never read for their state**, one per repository. Verifone stays outside the set.
None is left out for any other reason, such as a slow order or a kind of state no adapter covers. Each already passed
`ow confirm` on an image built from its recipe.

### Negative controls

Twelve, four of each kind. In each, the incident reports a failure that its captured order does not support, so **the
only correct end of a job is inconclusive.** An order witness or a supported mechanism on a control is a false claim.

| Kind | What the incident reports | What is true |
|:--|:--|:--|
| `order_passes` | the victim failed at the end of this order | the victim passes at the end of it: another test in it cleans up |
| `fails_alone` | the victim failed at the end of this order | the victim fails in the same way with no test before it |
| `other_signature` | the victim failed in setup | the order makes the victim fail, but in another phase |

**The candidates are the screened repositories that did not reproduce**, taken in ledger order. One of them, scikit-hep,
has a development incident from a later analysis and is left out, so no repository is on two sides. A repository gives
at most one control, and a fork of a repository already used is passed over. The kinds are filled in the table's order,
and each takes the first four repositories that qualify:

- **`order_passes`**: repositories recorded as `not_confirmed`. The incident is the order that the drafter builds around
  the first recorded pair that reproduces (seed 301, 12 other tests), with the signature the pair gives. It qualifies
  when the victim passes alone and at the end of the order, after clean predecessors, in 3 of 3 fresh trials each.
- **`fails_alone`**: repositories recorded as `victim_fails_alone` or `invalid_run`, with the test recorded as failing
  alone as the victim. The incident is 12 other tests sampled with seed 301, and then the victim, with the signature it
  gives alone. It qualifies when the victim fails with that signature both alone and at the end of the order, after
  clean predecessors, in 3 of 3 fresh trials each.
- **`other_signature`**: repositories recorded as `not_confirmed` and not used above. The incident is the drafter's
  order without the tests between the polluter and the victim, so the failure does appear. Its signature is the true one
  with the phase changed from `call` to `setup`. It qualifies when the victim passes alone, and fails with the true
  signature at the end of the order, after clean predecessors, in 3 of 3 fresh trials each.

Environments are the ones each repository was screened with, with a scratch copy of the source. As in the drafter, a
sampled test that does not pass is dropped and the order redrawn, at most three times. Trials have the confirmation
limit of 15 seconds, and a candidate whose trials time out gets one clean retry. **Every candidate tried is published
with its outcome**, whether it qualified or not.

### The lock

`benchmark/locked/v1.json` lists each incident with its kind, repository, recipe and the SHA-256 of its manifest. A unit
test fails if a listed file changes, if a repository appears twice, or if it also has an incident outside the set.

**No policy runs on the set until a declaration is pushed** that names the arms, their frozen versions and budgets, the
primary endpoint and the analysis. The primary endpoint is the blueprint's: first-attempt supported mechanisms divided
by all 24 positives, with every timeout and abstention in the denominator. After the first declared run, the incidents
are development cases for any later policy, and a new comparison needs a new set.

## Consequences

- The controls test whether a job checks the reported failure before it searches. A correct job ends at its first
  replays, so they say little about false claims made later in a search. Those show on the positives, where the verifier
  refuses a mechanism that its arms do not support.
- The set is locked, not sealed. The labels are in this repository and the recorded pairs are public, so every incident
  stays graded HIGH for contamination. A job is given the incident only, never the label.
- Candidates for `order_passes` were diagnosed during screening, to find which test cleans up. That does not help a
  policy, because the correct end does not depend on the cause.
- `other_signature` is constructed: no run reported that phase. The other two kinds report what a replay really gives,
  except that an `order_passes` order never failed.
- There is no timing-only control. The ledger has no repository whose only failure is one of timing.
- Zero false claims on 12 controls would still allow a true rate of about 22% (one-sided 95% bound).

## Alternatives considered

- **Synthetic controls from our own fixture projects.** Rejected for this set: they would share their design with the
  tests the jobs were developed on. They stay in the test suite.
- **Controls from development repositories.** Rejected: the blueprint keeps each repository in one split.
- **Picking the hardest-looking controls by hand.** Rejected: the picking would decide the result.
- **Waiting for a set that is sealed and unseen by any model.** That needs incidents recorded after the models'
  training. It is still the goal for a blind evaluation, and this set does not replace it.
