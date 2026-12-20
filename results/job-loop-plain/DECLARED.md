# Declared before the run: the plain search against the fixed policy

Written 2026-12-20, before any job of this run. [ADR 0025](../../docs/decisions/0025-comparison-arms.md) says the model
is compared with the better of two methods that use none, and that the choice is made on development incidents. This run
makes it.

## What runs

- **Two arms,** both without a model, with job policy 6 and its default budget: **fixed** (`--strategy ranked`) and
  **plain** (`--strategy ddmin`).
- **37 development incidents:** the 32 of [policy 4's development run](../job-loop-policy4/README.md) and the 5 of its
  [held-out run](../job-loop-policy4-heldout/README.md), which are development cases since then. 74 jobs. None is in the
  [locked set](../../benchmark/locked/README.md).
- **Both arms of an incident run one after the other,** in an order drawn per incident with `random.Random(20261220)`.
  One `ow collect` on the image comes before each job.
- **Every mechanism claim is judged by the independent verifier.** A claim on the same pair, handle, image and source
  tree as an earlier verdict takes that verdict. Any other is verified and signed.

## What decides

The stronger arm is the one with, in this order:

1. more mechanisms the verifier supports;
2. if equal, more jobs that end with a claim, mechanism or order witness;
3. if equal, fewer replays paid for.

The model's arm is then compared with that one on the locked set. Both still run there.

## What is expected

These come from records of the same incidents: the [published](../search-heldout/README.md) `ddmin` searches, and what
each restore did in earlier jobs. So the run checks the new code and its cost. It cannot surprise much, and it is not
evidence about other projects.

1. **The same 11 supported mechanisms in both arms:** parse_it, identixone-version, config-better, chuda, django-hug,
   clashogram, crom, pyMeterBus, terrascan, engfmt and policyuniverse.
2. **ljson: each arm claims a handle the verifier does not support.** Fixed claims `test.test_ljson_disk:data`. Plain
   claims `test.data:data`, which comes first by name.
3. **An order witness on the other 25,** in both arms.
4. **The same polluter in both arms, except on pydbvolve,** where narrowing alone finds another test that is also a
   polluter.
5. **Replays: 283 for fixed and 326 for plain,** if none times out. Plain costs more on 13 incidents, and one fewer on
   coinbase, where the reading follows a decoy.

So the expected decision is **fixed, on replays alone**. If it holds, the static reading saves replays on these
incidents and finds nothing more.

## What would change the plan

- **Plain verifies a mechanism that fixed does not:** plain becomes the comparator if it has more in total, and the
  report says which step of the fixed policy lost it.
- **A fixed job differs from policy 4's in its claim,** other than by a timeout: the freeze of policy 6 is in doubt, and
  nothing runs on the locked set until the cause is known.

## Faults

- A replay past 15 seconds is a result, not a fault. The job is not rerun. sporco closed on one in its held-out run, and
  may again.
- A job that ends because the container engine or the host stopped is rerun once in a fresh ledger, and both are
  reported.
