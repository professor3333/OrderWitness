# ADR 0030: Policy 7, a model that reads code before it restores

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0029](0029-code-index.md) (the code index, whose stage 3 this is),
  [ADR 0024](0024-claim-only-what-was-rescued.md) (policy 6) and [ADR 0025](0025-comparison-arms.md) (the frozen arms)

## Context

The product's model is asked one question. Once the fixed policy has witnessed the polluter, and the polluter writes
two or more issued state handles, the model chooses which of them to restore, and claims a mechanism only for one
whose restore rescued the victim. Under policy 6 it chooses from the handles' names, the static reading's hints and
the receipts so far. It never sees the victim's code or the code that reads a key.

On the development incidents, 8 jobs reach that question. The 7B verified 3 mechanisms on them, the fixed policy
verified the same 3 without a model, and the 1.5B verified none
([results](../../results/job-loop-policy6/README.md)). ADR 0029's stage 2 found that `locate` puts the polluter's
writer among its first five results for 5 of 11 verified handles, against 3 for a text search
([results](../../results/code-index/README.md)). So the tools work on these trees, and stage 3 asks whether a model
chooses better with them.

Policy 6 is frozen for the paired comparison on the locked set (ADR 0025), which has not run. A frozen arm is the
digest of its policy, so whatever this adds must leave a policy 6 job exactly as it is.

## Decision

**Policy 7 is policy 6 with `locate` and `read` offered to the model while it chooses restores, and only then.**

- **Opt-in.** `ow investigate --reads-code` runs policy 7, and only with a model in the `handles` role. Without the
  option a job is policy 6, with the same digest, so the locked comparison's arms still run at the head of `main`. The
  one-shot and general-agent arms are not changed.
- **The index** is built from the job's tree when the job starts, and only for policy 7. Its tree digest must be the
  job's; if it is not, the job stops before any decision, because the tree changed under it.
- **What the schema allows.** Besides policy 6's restores, claims and stop, a decision may be `locate` with at most 8
  results, or `read` of an issued span with at most 50 lines. Span handles are issued only by `locate`. Both are paid
  as reads (ADR 0029): one decision, one tool call and the tokens of the prompts that follow. Nothing they return is
  run. A query spelled as a state handle, as the task lists them (`env:KEY`, `attr:MODULE:QUALNAME`), is matched by
  the name it names.
- **What the model is shown.**
  - A `locate` is one step line, with its results as the tool gave them.
  - A `read` is one step line naming the span, and its lines go into a `SOURCE` section of the task, marked as data
    like every other section. The section holds only the newest read, at most 1,536 tokens by the pack's estimate. A
    longer read is cut at a line, and the section says from which offset to read on. Earlier reads keep only their
    step line.
  - The rest of the pack keeps its 2,560 tokens, so a decision's prompt stays under 4,096 estimated tokens, within
    the 6,656 a call may send.
- **Repeats.** A `locate` or `read` the model already made is answered from its earlier step without paying again, and
  counts as no progress, as a repeated probe does. Two steps without progress still end the model's turn.
- **Prompts.** System `v4` and task `v3`, copies of `v3` and `v2` with the two tools, the `SOURCE` section, and one
  added rule: reading costs a decision, so read what would change the next restore.

## Measurement

Before any job runs, a declaration names the 8 incidents that reach the model, the models, the seeds and the budget,
and what is compared with policy 6's published runs of the same jobs: verified mechanisms, false claims, restores,
replays, decisions, reads and input tokens. The 1.5B runs first, and the 7B when the machine has the memory for it
([#127](https://github.com/professor3333/OrderWitness/issues/127)). Policy 7 becomes the product's model policy only
if it verifies more mechanisms than policy 6, with the same model, at no more replays. It enters the locked comparison
only if a declaration names it before that comparison runs.

## Alternatives considered

- **Replace policy 6.** Rejected: the locked comparison's model arms would then run only from an old commit, or would
  change before they were measured.
- **Offer the tools to every arm.** Rejected for now. The general agent and the one-shot model are comparison arms
  with their own prompts (ADR 0025); giving them code is a separate change to measure.
- **Show every read in full.** Rejected: one 100-line read can take the whole pack, and the oldest steps, which hold
  the receipts a claim must cite, would be the first to go.
- **Let the fixed policy read code.** It already reads the polluter's source statically to order the restores
  (ADR 0019). The question here is whether a model's reading adds to that.

## Consequences

- A model can look at the victim and at the code that reads or writes a handle before it spends a replay.
- Reading costs decisions and input tokens, and the job's caps are unchanged, so a model that reads a lot restores
  less.
- Source text reaches the model's prompt. It stays out of every published record, as before: results show only step
  lines with paths, qualnames, line ranges and digests.
- Policy 6 jobs are unchanged. A test holds their digest and their prompts.

## Amendment, 2026-12-22: the 1.5B measured

The 1.5B ran policy 7 on the 8 declared incidents ([results](../../results/job-loop-policy7/README.md)). All three
declared expectations held: no verified mechanism, `locate` or `read` on 4 of the 8 jobs, and 59 replays against
policy 6's 65. **The decision rule was not met, so policy 6 stays the model policy.**

- **The 6 replays saved are restores the model did not make.** It restored one handle in all, where under policy 6 it
  restored one on 7 jobs. Under policy 6 one of those restores rescued ljson's victim and led to a claim the verifier
  refused; here there was no such claim, and no supported one.
- **Its lookups missed the state that explains the failure.** It looked up a neighbouring key on config-better, the
  signed control on terrascan, and, on wcraas, a key whose restore is known not to rescue the victim, which it then did
  not restore. Every job ended with the model's order-witness claim.
- The 7B is still to be measured under a declaration of its own, when the machine has the memory for it
  ([#127](https://github.com/professor3333/OrderWitness/issues/127)).
