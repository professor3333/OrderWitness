# ADR 0024: Job policy 6: a mechanism claim is offered only after a rescue

- **Status:** Accepted
- **Date:** 2026-12-19
- **Amends:** [ADR 0022](0022-what-a-job-shows-its-model.md) (which handles a claim may name)

## Context

Job policy 5 lets a model claim any handle the witnessed polluter writes as the mechanism. That includes a handle whose
restore has just failed to rescue the victim, and one that no restore has tried. The submission gate refuses such a
claim, because no receipt shows a rescue, and each refusal costs one model decision
([#114](https://github.com/professor3333/OrderWitness/issues/114)).

This is common. On the 8 development incidents that reach a model, the 1.5B made such a claim on 7, under
[policy 4](../../results/job-loop-models/README.md) and again under [policy 5](../../results/job-loop-policy5/README.md).
The 7B made one on 3 of the 8 under policy 4. ADR 0022 left the question open, because the answer changes what is asked
of a model and not only what it is told.

It has to be settled now. The paired comparison on the [locked set](../../benchmark/locked/README.md) needs a frozen
policy, and no policy can change after that run is declared.

## Decision

**The schema offers a mechanism claim only for a handle whose restore has rescued the victim in this job.** Before any
rescue, a model can restore a handle, read a receipt, claim the order witness or stop. The offer and the gate use the
same rule: a replay of exactly the polluter and then the victim, in which the handle was found changed and put back and
the victim passed.

**The prompt says so too.** A model is held to the schema but never sees it, so without the sentence it would be steered
away from a claim it thinks it can make. The system prompt becomes v3, and one sentence differs from v2. The task prompt
stays at v2.

**This is job policy 6.** The fixed policy already claimed only after a rescue, so its choices do not change.

## Consequences

- A claim without a rescue can no longer be written, so it no longer costs a decision.
- **The number of refused claims stops measuring a model.** Reports under policies 4 and 5 count how often each model
  claimed too early. Under policy 6 that count says nothing, and results must not present a low one as an improvement in
  a model. What still measures a model is which handle it restores, when it gives up, and what the verifier says of its
  claims.
- A model that would have claimed too early must now do something else. If it settles for the order witness while handles
  are left untried, the job ends there, as it already could.
- The gate keeps its check. A claim can still cite the wrong receipts, and a reply is never trusted because a schema
  shaped it.
- A rescue is still not a verdict. Under policies 4 and 5 the 1.5B claimed ljson's `test.data:data` after a real rescue,
  and the verifier did not support it.

## Result

Dated 2026-12-20. The [declared run](../../results/job-loop-policy6/README.md) on the 8 development incidents met every
expectation, so by the rule declared before it, policy 6 is frozen for the comparison. The fixed policy was unchanged,
and the 7B kept its three mechanisms. The 7B also claimed a handle on ljson that the verifier does not support, which
it had not done under policy 4.

## Alternatives considered

- **Keep policy 5.** The refusals would go on showing how often a model claims too early. That is known for both models,
  and in the comparison each refusal would use up a decision without testing anything.
- **Let the controller claim as soon as a restore rescues,** as the fixed policy does. The model would then only choose
  the next handle. That may be the better product, but it takes the last judgement away from the model just before the
  run that measures it.
- **Withhold the order-witness claim until every handle has been tried.** Giving up early is a choice the comparison
  should show. Forcing every restore would turn the adaptive loop into the fixed one in another order.
