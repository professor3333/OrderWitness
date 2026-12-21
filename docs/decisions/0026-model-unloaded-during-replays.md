# ADR 0026: No model in memory while a replay runs

- **Status:** Accepted
- **Date:** 2026-12-21

## Context

Three arms of the paired comparison ([ADR 0025](0025-comparison-arms.md)) ask the 7B model. On the machine that runs
the comparison, an M1 with 8 GB, a loaded 7B slows the replays that run beside it
([#127](https://github.com/professor3333/OrderWitness/issues/127)):

- In an unpublished trial of the two new model arms on development incidents (2026-12-20), 6 of the 7 jobs that finished
  hit the 15-second replay limit at least once. Ten replays hit it, the slowest after 37.1 s. In 4 jobs the references
  timed out, so the model was never asked. The trial was stopped when the host ran critically low on memory.
- In the published runs of job policies 4 to 6, replays took a median of 2.8 times as long beside the 7B as beside the
  1.5B, and vcdriver's references timed out twice before the 7B was asked anything.

A replay past the limit is invalid evidence, and a job whose references time out closes without an answer. So a loaded
model can cost an arm incidents for a reason that has nothing to do with what the model decides. It also inflates the
arm's runner-seconds, the comparison's second measure. ADR 0025 shuffles the order of arms and reports timeouts per arm,
which makes the cost visible but does not remove it.

## Decision

**In every arm that asks a model, the model is loaded for each decision and unloaded before each replay.**

- `ow investigate --model-loaded decision` starts the pinned server when a prompt is first measured or sent, and stops
  it as soon as the answer is back (`ServedPerDecision`).
- The job's runner calls the provider's `release` before every replay (`QuietRunner`). A prompt that was measured but
  never sent, because the budget refused it, therefore cannot leave the model in memory for the next replay.
- The arms without a model are unchanged. No replay in any arm then shares the machine with a model.
- The default stays `--model-loaded job`, so the commands behind earlier results still do what they did.

A decision should not depend on how the model was served. Decoding is fixed by the pin (temperature and seed), the
server has one slot, and no prompt is cached between requests, so the same prompt should get the same answer either
way. That is measured, not assumed (below). The weights are checked against the pin once per job, as before. The ledger
and its keys do not change.

## Alternatives

- **A longer replay limit for every arm.** Every arm would be treated alike, but the replays beside a model would still
  be slower, so the runner-seconds would still differ for a reason outside the decisions. It would not stop the host
  running out of memory, which ended the trial. Every locked incident was confirmed within 15 seconds, so the limit
  itself needs no change.
- **Keeping the model loaded and reporting timeouts.** This is what ADR 0025 did. The comparison would then partly
  measure the host's memory.
- **Pausing the server during a replay.** A stopped process keeps its memory, including the model's GPU buffers, so
  pausing frees nothing.

## Consequences

- Each decision pays for starting the server and loading the weights. That time belongs to the arm, and is reported as
  part of its cost.
- **To measure before the comparison is declared,** on a machine with at least half its memory free and no other
  container running:
  1. the same replays with no model loaded, and beside the idle 7B;
  2. the time to load the 7B for a decision;
  3. that the same prompts get the same answers with the model loaded per job and per decision.

  The results and a dated amendment will follow here. If the answers differ, this decision is withdrawn.
- The comparison's declaration names `--model-loaded decision` for the three model arms.
