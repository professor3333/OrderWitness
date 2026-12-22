# Model card: the job loop's decision models

OrderWitness trains nothing. A job can ask a pinned, frozen local model to choose its next action when the fixed
policy has more than one plausible move. Two are pinned, Qwen2.5-Coder 1.5B and 7B. This card describes them, what they
are used for, and what has been measured about them so far. In short: **neither has added anything over the fixed policy
on any incident measured so far. The 7B matches the policy's choices, at a much higher cost; the 1.5B does not.**

## Intended use

- **What it does:** it chooses the next action of an `ow investigate` job, under a hard budget. Only the fixed
  policy can ask it, and so far only when a polluter changed several values: then it picks which value to restore.
- **What it chooses from:** the actions a grammar compiled for that job allows. It names tests, values and receipts
  by the handles issued to the job, never by path or value ([ADR 0013](decisions/0013-typed-tool-actions.md),
  [ADR 0015](decisions/0015-local-inference.md)).
- **What it never does:** issue a verdict. Its claims go through the submission gate, which requires the job's own
  receipts, and then through the independent verifier, which replays every claim itself.

**Not for:**
- declaring a test fixed, not flaky, or safe to quarantine;
- editing source, or proposing a patch;
- replacing CI;
- parallel-worker races or external services;
- hostile or unreviewed code;
- sending private source to a hosted provider.

## The pinned models

| | 1.5B | 7B |
|:--|:--|:--|
| Model | Qwen2.5-Coder-1.5B-Instruct, GGUF, Q4_K_M, the blueprint's small comparator | Qwen2.5-Coder-7B-Instruct, GGUF, Q4_K_M, the blueprint's primary model |
| Source, on Hugging Face | `Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF`, revision `f86cb2c1fa58255f8052cc32aeede1b7482d4361` | `Qwen/Qwen2.5-Coder-7B-Instruct-GGUF`, revision `13fb94bfda8c8cf22497dc57b78f391a9acb426a` |
| Weights | `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`, 1,117,320,768 bytes, SHA-256 `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046` | `qwen2.5-coder-7b-instruct-q4_k_m.gguf`, 4,683,073,536 bytes, SHA-256 `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c` |
| Model ID | `qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b` | `qwen2.5-coder-7b-instruct-q4_k_m@6aad284b296b` |

The same for both:
- **License:** Apache-2.0. The user downloads the weights, which are never redistributed. The file is checked byte for
  byte before a server starts.
- **Runtime:** llama.cpp `llama-server`, build `b11960-8642541b2`, on a private UNIX socket. Another build is refused.
- **Chat template:** SHA-256 `4e9918361c284a93880606d182d64da6a9fe97cdc1f5c5a78c1c8840444246fc`, reported by the server
  and checked.
- **Decoding:** temperature 0, seed 0, an 8,192-token context, at most 1,536 output tokens a call.
- **Prompts:** `src/orderwitness/prompts/{system,task}/v2.txt` by default. `v1` stays because earlier results cite it.
  Each job records the digests of the prompts it used.

A model ID ends in a digest of the whole pin, so a change to any part is a different model and starts a distinct run.
The pins live in [`src/orderwitness/providers/pins.py`](../src/orderwitness/providers/pins.py).

## What goes into a prompt, and what never does

**In a prompt:**
- the victim and the incident's signature;
- the tests in the captured order, as integer handles;
- each receipt so far, as a scrubbed observation: outcome, phase, exception type and which handles changed;
- the hypotheses already tested, and the budget left.

**Never in a prompt:**
- a captured state value, or whether one was present (values stay in the guest or the verifier's memory);
- how long a replay took, since job policy 5: it differs between fresh runs and changed some of the 1.5B's choices
  ([ADR 0022](decisions/0022-what-a-job-shows-its-model.md));
- a dataset label;
- another job's decisions, or another evaluation arm's results.

Source, test output and logs are marked as data. Permissions are enforced in code, not by the prompt.

## Measured

[ACTUAL RESULT] All on one Apple M1 with 8 GB of memory, every layer on the GPU.

**At the decision boundary** ([model smoke](../results/model-smoke/README.md): five synthetic cases, each asked
twice):

| Model and grammar | Replies accepted | Same reply twice | p50 / p95 latency |
|:--|:--:|:--:|:--:|
| 1.5B, the general schema | 0 of 10 | 5 of 5 | 2.3 s / 15.2 s |
| 1.5B, one variant per recipe and claim level | 0 of 10 | 5 of 5 | 2.7 s / 22.1 s |
| 1.5B, the schema narrowed to the job's issued handles | **10 of 10** | 5 of 5 | 1.9 s / 14.0 s |
| 7B, the narrowed schema | **10 of 10** | 5 of 5 | 12.2 s / 92.4 s |

A valid reply is not a good one. With the narrowed schema, the 1.5B chose the same probe in all five cases, and the 7B
in four of them. In one case the right move was to stop, and neither did.

**In the job loop**, on development incidents, with the same tools and budgets as the fixed policy. Supported mechanisms
count the whole arm, including jobs that never reach a model:

| Run | Incidents | Fixed policy: supported | Model arm | Model arm: supported | Model decisions |
|:--|:--:|:--:|:--|:--:|:--:|
| [First loop](../results/job-loop/README.md) | 13 | 2 | 1.5B | 2 | 25; every job it was asked on ended without progress |
| [Policy 2](../results/job-loop-search/README.md) | 13 | 3 | 1.5B | 2 | 6 |
| [Policy 3](../results/job-loop-policy3/README.md) | 13 | 3 | 1.5B | 2 | 6 |
| [Policy 4](../results/job-loop-models/README.md) | 32 | 9 | 1.5B | 6 | 21 |
| | | | 7B | 8 | 52 |
| [Policy 5](../results/job-loop-policy5/README.md), a check of its two changes | 8 | 3 | 1.5B | 0 | 22 |
| | 2 | 1 | 7B | 1 | 4, all on one incident; the other job timed out first |
| [Policy 6](../results/job-loop-policy6/README.md), a claim only after a rescue | 8 | 3 | 1.5B | 0 | 15 |
| | 8 | 3 | 7B | 3 | 35; one job timed out before it was asked |
| [Policy 7](../results/job-loop-policy7/README.md), with `locate` and `read` | 8 | – | 1.5B | 0 | 14 |

- **The 1.5B claims too early.** Under policies 2 to 4 it was asked in 12 jobs in all. Each time it claimed a mechanism
  after one restore or none. The submission gate refused 11 of those claims, whose handle no restore had shown to
  rescue the victim. The verifier refused the twelfth.
- **The 7B tests first.** Asked on 8 incidents under policy 4, it made the fixed policy's three verified mechanism
  claims, and no mechanism claim of its own got past the gate. It used 37 restore replays where the fixed policy used
  22, and about 21 minutes of inference. Under policy 6 it made the same three, and a fourth on ljson, which the
  verifier had refused when the 1.5B made it.
- **Reading code did not help the 1.5B.** Under policy 7 it located or read on 4 of the 8 jobs, looked up the
  explaining state on none of them, and claimed only order witnesses. It restored one handle in all, where under
  policy 6 it restored one on 7 jobs.
- **The 7B is heavy for this machine.** Replays took a median of 2.8 times as long as beside the 1.5B. Two jobs that
  never reach a model closed on timeouts, which cost the arm one mechanism the fixed policy has.

## Known failure modes

Seen in the results above:
- breaking a rule that lived in a validator and not in the schema, until the grammar said it;
- claiming a mechanism its own restore had refuted, or that no restore had tried. Since policy 6, a job offers a claim
  only after a rescue ([#114](https://github.com/professor3333/OrderWitness/issues/114)), so its reports no longer show
  how often a model would do this;
- the same action whatever the case, including where stopping was right;
- repeating an action with nothing new to learn from it, which the loop's no-progress rule ends;
- confusing a value whose restore rescues the victim with one that is sufficient: the 1.5B's claim on ljson, which the
  transfer arm refuted;
- restoring keys the polluter never writes, when the job offers them (the 7B). Since policy 5, a job does not
  ([#109](https://github.com/professor3333/OrderWitness/issues/109));
- choosing differently when only the replay times in its prompt change (the 1.5B). Since policy 5, a prompt holds none
  ([#108](https://github.com/professor3333/OrderWitness/issues/108)).

From the design, and not yet measured:
- a cleaner test masking a failure;
- prompt injection through source, test output or logs. The one injection case offered no shell action to choose, so
  it shows little;
- recalling public pairs from training data: every incident here is public.

Agreement between the model and the fixed policy is not correctness. Only the verifier's replays count.

## Release process

- A model is qualified on synthetic smoke cases and development incidents, never on a held-out or sealed set.
- A model, quantization, template, runtime or prompt change is a new model ID and a distinct, labelled run.
- Until a paired comparison on a locked set shows a model adds value at a matched budget, the fixed policy is the
  default and the model is opt-in.
