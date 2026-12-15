# Model card: the job loop's decision model

OrderWitness trains nothing. A job can ask a pinned, frozen local model to choose its next action when the fixed
policy has more than one plausible move. This card describes that model, what it is used for, and what has been
measured about it so far. In short: **on every incident measured so far, it has added nothing over the fixed policy.**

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

## The pinned model

| | |
|:--|:--|
| Model | Qwen2.5-Coder-1.5B-Instruct, GGUF, Q4_K_M, the blueprint's small comparator |
| Source | `Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF` on Hugging Face, revision `f86cb2c1fa58255f8052cc32aeede1b7482d4361` |
| Weights | `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`, 1,117,320,768 bytes, SHA-256 `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046`, checked byte for byte before a server starts |
| License | Apache-2.0. The weights are downloaded by the user and never redistributed. |
| Runtime | llama.cpp `llama-server`, build `b11960-8642541b2`, on a private UNIX socket. Another build is refused. |
| Chat template | SHA-256 `4e9918361c284a93880606d182d64da6a9fe97cdc1f5c5a78c1c8840444246fc`, reported by the server and checked |
| Decoding | temperature 0, seed 0, 8,192-token context, at most 1,536 output tokens a call |
| Model ID | `qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b`: the name and a digest of the whole pin, so a change to any part is a different model and starts a distinct run |
| Prompts | `src/orderwitness/prompts/{system,task}/v2.txt` by default; `v1` stays because earlier results cite it. Each job records the digests of the prompts it used. |

The pin lives in [`src/orderwitness/providers/pins.py`](../src/orderwitness/providers/pins.py). The blueprint's
primary model, the 7B, is not pinned yet ([#75](https://github.com/professor3333/OrderWitness/issues/75)).

## What goes into a prompt, and what never does

**In a prompt:**
- the victim and the incident's signature;
- the tests in the captured order, as integer handles;
- each receipt so far, as a scrubbed observation: outcome, phase, exception type and which handles changed;
- the hypotheses already tested, and the budget left.

**Never in a prompt:**
- a captured state value, or whether one was present (values stay in the guest or the verifier's memory);
- a dataset label;
- another job's decisions, or another evaluation arm's results.

Source, test output and logs are marked as data. Permissions are enforced in code, not by the prompt.

## Measured

[ACTUAL RESULT] All on one Apple M1 with 8 GB of memory, every layer on the GPU.

**At the decision boundary** ([model smoke](../results/model-smoke/README.md): five synthetic cases, each asked
twice):

| Grammar compiled from | Replies accepted | Same reply twice | p50 / p95 latency |
|:--|:--:|:--:|:--:|
| the general schema | 0 of 10 | 5 of 5 | 2.3 s / 15.2 s |
| one variant per recipe and claim level | 0 of 10 | 5 of 5 | 2.7 s / 22.1 s |
| the schema narrowed to the job's issued handles | **10 of 10** | 5 of 5 | 1.9 s / 14.0 s |

A valid reply is not a good one. With the narrowed schema, the model chose the same probe in all five cases. In one
of them the right move was to stop.

**In the job loop**, on 13 development incidents with the same tools and budgets as the fixed policy:

| Run | Fixed policy: supported mechanisms | Model: supported mechanisms | Model decisions |
|:--|:--:|:--:|:--:|
| [First loop](../results/job-loop/README.md) | 2 | 2 | 25; every job it was asked on ended without progress |
| [Policy 2](../results/job-loop-search/README.md) | 3 | 2 | 6 |
| [Policy 3](../results/job-loop-policy3/README.md) | 3 | 2 | 6 |

Under policies 2 and 3, the model was asked twice per run, each time when a polluter had written several keys. Each
time, it claimed a key whose restore had failed, and the submission gate refused the claim. On config-better it never
tried the key that explains the failure. Every mechanism in the model arms came from the fixed path, which runs
before the model is asked. Policy 4's runs had no model arm.

## Known failure modes

Seen in the results above:
- breaking a rule that lived in a validator and not in the schema, until the grammar said it;
- claiming a mechanism its own restore had refuted;
- the same action whatever the case, including where stopping was right;
- repeating an action with nothing new to learn from it, which the loop's no-progress rule ends.

From the design, and not yet measured:
- confusing a value that changed with one that is sufficient;
- a cleaner test masking a failure;
- prompt injection through source, test output or logs. The one injection case offered no shell action to choose, so
  it shows little;
- recalling public pairs from training data: every incident here is public.

Agreement between the model and the fixed policy is not correctness. Only the verifier's replays count.

## Release process

- A model is qualified on synthetic smoke cases and development incidents, never on a held-out or sealed set.
- A model, quantization, template, runtime or prompt change is a new model ID and a distinct, labelled run.
- Until a paired comparison on a locked set shows the model adds value at a matched budget, the fixed policy is the
  default and the model is opt-in.
