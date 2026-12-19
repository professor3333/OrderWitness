# ADR 0022: Job policy 5: no replay times in the prompt, and only the polluter's handles on offer

- **Status:** Accepted
- **Date:** 2026-12-19
- **Amends:** [ADR 0013](0013-typed-tool-actions.md) (what a model sees of a replay) and
  [ADR 0017](0017-searching-policy.md) (the schema of a restore decision)

## Context

Running both local models under job policy 4 ([results](../../results/job-loop-models/README.md)) showed two faults in
what a job gives its model. Neither is the model's.

- **The prompt held a clock reading.** Each observation included how long its replay took. That was the only part of a
  prompt that differed between two fresh runs of the same job, and it could change the answer. With nothing else
  changed, the 1.5B made another first choice in 4 of 80 prompts, and the 7B in 0 of 40
  ([#108](https://github.com/professor3333/OrderWitness/issues/108)). A fixed seed and temperature 0 cannot make a run
  repeatable while that is so, and a comparison between two policies carries the noise.
- **The schema offered handles that could not matter.** A model is asked which handle to restore after the witnessed
  polluter. The schema listed every handle issued in the job, including environment keys that only other tests in the
  order write. After this polluter those keys are unchanged, so restoring one cannot rescue the victim. 8 of the 7B's
  37 restores were of such keys ([#109](https://github.com/professor3333/OrderWitness/issues/109)). The prompt already
  listed only the polluter's handles, so the prompt and the schema disagreed.

## Decision

**A model is never shown how long a replay took.** An observation is rendered without its time, in the probe's result
and in `evidence`, which no longer has a `duration` field to ask for. The time stays in the receipt and the ledger, and
the job's report gives it at the end of each replay's line. The blueprint's `probe` tool returns a duration (§14). This
departs from it: the replay budget is counted in replays, which the prompt still states, and a replay that hits its
limit is still shown as `TIMEOUT`.

**A restore or a mechanism claim may name only a handle the witnessed polluter writes** in the static reading, or was
observed to change. These are the handles the fixed policy restores. When each has been restored, the schema leaves a
claim, a look at earlier receipts or a stop.

**Both change what a model decides from, so this is job policy 5.** The prompt files stay at v2, because their text was
already right. The fixed policy's own choices do not read the rendered observation, so they are unchanged.

## Consequences

- Two fresh runs of a job whose replays have the same outcomes now ask the model the same prompts under the same
  schemas. A unit test runs one job twice with different replay times and compares every request.
- A prompt can still differ between fresh runs when an outcome does, for example when one replay times out.
- A model can no longer weigh a slow replay against a fast one. None was ever asked to: the budget is in replays.
- Results under policy 4 stay as published. Their report lines give the time inside the observation, not after it.

## Alternatives considered

- **Round the times, or show them as "fast" or "slow".** A reading near a boundary would still change the prompt.
- **Let the registry refuse a restore of another test's handle.** The refusal would cost a decision. The schema can
  keep the choice from being written at all, as it does for handles already tried.
- **Offer a mechanism claim only for a handle whose restore rescued the victim.** The submission gate already refuses
  the others, 10 times under policy 4. That would change what is asked of the model, not correct what it is told, so
  it is left to a policy of its own.
