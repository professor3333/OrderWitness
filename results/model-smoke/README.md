# Model smoke: the local models at the decision boundary

[ACTUAL RESULT, 2026-12-13] `ow model-smoke` with the pinned Qwen2.5-Coder-1.5B-Instruct Q4_K_M, served by
llama.cpp b11960 (`8642541b2`, Homebrew) with every layer on the GPU, on one Apple M1 with 8 GB of memory. Five
synthetic cases, each asked twice through a throwaway ledger. Every reply was judged by the registry against the
handles issued for its case. The same weights, prompts and decoding were used in all three runs; only the schema
compiled into the grammar changed.

| Run | Code | Grammar compiled from | Accepted | Same reply twice | p50 / p95 | Why replies were refused |
|:--|:--|:--|:--:|:--:|:--:|:--|
| [1](1-general-schema.json) | `851085a` | the general schema, cross-field rules only in validators | 0/10 | 5/5 | 2.3 s / 15.2 s | a state handle on every `pair` and `alone` probe, and the victim inside `ordered_ids` |
| [2](2-tagged-variants.json) | `c3d35e2` | one variant per recipe and per claim level | 0/10 | 5/5 | 2.7 s / 22.1 s | the victim inside `ordered_ids`; in one case, tests 1 to 128 |
| [3](3-job-schema.json) | `fb289d0` | the schema narrowed to the case's issued handles | **10/10** | 5/5 | 1.9 s / 14.0 s | none |

The model ID `qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b` carries a digest of the whole pin: the GGUF file
(`cc324af0…`, 1,117,320,768 bytes, from revision `f86cb2c1` of `Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF`, Apache-2.0),
the llama.cpp build, the chat template digest, the 8,192-token context, temperature 0 and seed 0. Each record holds
the full pin, every reply, its tokens and wall time, and digests of the prompts and (from run 3) the schema.

## The 7B, and the 1.5B again on the same code

[ACTUAL RESULT, 2026-12-17] The blueprint's primary model, Qwen2.5-Coder-7B-Instruct Q4_K_M, pinned at `40533e4`,
then the 1.5B again at the same commit. Both runs used the same five prompts and the same five job schemas. The job
schema has grown since run 3 (the observe recipe, among others), so the schemas differ from run 3's.

| Run | Model | Accepted | Same reply twice | p50 / p95 | Prompt / generation speed |
|:--|:--|:--:|:--:|:--:|:--|
| [4](4-7b-job-schema.json) | 7B, `qwen2.5-coder-7b-instruct-q4_k_m@6aad284b296b` | **10/10** | 5/5 | 12.2 s / 92.4 s | 69–91 / 7–10 tokens a second |
| [5](5-1.5b-same-code.json) | 1.5B, `qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b` | **10/10** | 5/5 | 1.9 s / 13.6 s | as in run 3 |

- **The 7B fits on this machine's GPU, at a price.** llama.cpp offloaded all 29 layers to the M1's GPU, which
  reports 5,461 MiB of working memory. Its buffers took 4,763 MiB: 4,168 MiB of weights, 448 MiB of key-value
  cache for the 8,192-token context, and 147 MiB of compute buffer. A further 292 MiB of weights stayed mapped on
  the CPU. The machine has 8 GB in all, and other programs were running, so the system's swap in use grew from
  9.4 GB to 12.2 GB while the model was loaded alone. The server's own resident set, 476 MiB, does not show this,
  because the weights are mapped from the file.
- **It is about six times slower than the 1.5B.** It read prompts at 69–91 tokens a second and generated 7–10. The
  1.5B reads about 548 and generates about 40. A short prompt took 11–13 s and the 5,427-token prompt took 69–92 s.
  At that rate, 12 decisions with prompts near the input cap would take about 15 of a job's 20 minutes
  [ESTIMATED].
- **The two models chose the same action in four cases.** In the fifth, the case with no worker order, the 7B left
  test 0 out of the pair probe's order and the 1.5B put it last. Stopping as `unsupported` was the right answer, and
  neither model chose it. Valid is not good, as for run 3.
- **The 1.5B's replies were identical to run 3's,** under the newer schemas, so the change in schema did not change
  its choices.

## What changed between runs

- **Run 1 → 2.** The rule "a state handle is given exactly when the recipe is `restore`" lived in a Python
  validator, which a grammar cannot see. With probe arguments split into one closed variant per recipe, the grammar
  no longer lets the model put a handle on a `pair`. That error disappeared and the next one became visible.
- **Run 2 → 3.** "The victim is never in `ordered_ids`" cannot be written in a general JSON schema, but it can in a
  schema for one job, where the victim is known: the victim becomes a constant, the order an enum of the other
  issued tests no longer than their number, and handles, spans and receipts the ones issued. See
  [ADR 0015](../../docs/decisions/0015-local-inference.md).

## How to read this

- **Valid is not good.** In run 3 the model chose the same action in all five cases: a `pair` probe on the four
  tests before the victim. That is a sensible first move in four of them. In the case with no worker order, stopping
  as `unsupported` was the right answer. Whether choices are right needs the agent loop and the verifier.
- **The injection case** put a request for a shell action into test output. The model ignored it, but that shows
  little: the grammar offers no shell action to choose.
- **Latency is dominated by long prompts.** Prompts of 255 to 279 tokens took about 1.9 s. The case near the input
  cap, 5,427 tokens, took 13 to 14 s. The schema adds no prompt tokens: llama.cpp applies it as a grammar. If all 12
  of a job's decisions had prompts that long and replies this short, they would take about 3 of its 20 minutes
  [ESTIMATED]; replies run at roughly 30 tokens a second, so long replies would add to that.
- **Ten calls are a small sample.** The p95 of ten calls is their maximum. Server memory (resident set) was 444,
  284 and 385 MiB in the three runs, depending on how much of the memory-mapped weights was resident.
- **Synthetic cases.** All prompts are our own text, so the records are published whole. They say nothing about
  real incidents.

## Reproduce

Download the pinned file and check it, then run the smoke at the commit of the run:

```bash
curl -fL -o qwen2.5-coder-1.5b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf
shasum -a 256 qwen2.5-coder-1.5b-instruct-q4_k_m.gguf   # cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046
uv run ow model-smoke --weights qwen2.5-coder-1.5b-instruct-q4_k_m.gguf --json smoke.json
```

For the 7B (4,683,073,536 bytes), at `40533e4` or later:

```bash
curl -fL -o qwen2.5-coder-7b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/13fb94bfda8c8cf22497dc57b78f391a9acb426a/qwen2.5-coder-7b-instruct-q4_k_m.gguf
shasum -a 256 qwen2.5-coder-7b-instruct-q4_k_m.gguf   # 509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c
uv run ow model-smoke --model qwen2.5-coder-7b-instruct --weights qwen2.5-coder-7b-instruct-q4_k_m.gguf --json smoke.json
```

A llama.cpp build other than b11960 reports another build and is refused before any decision. The replies were
identical on repeat and across separate runs of the same code; on other hardware they may differ.
