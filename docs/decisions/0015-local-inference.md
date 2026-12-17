# ADR 0015: A pinned local model, served on a private socket, held to a grammar per job

- **Status:** Accepted; amended 2026-12-17 (the 7B is pinned and measured)
- **Date:** 2026-12-13

## Context

ADR 0014 fixed the provider contract and paid for every call through the ledger, against a scripted stand-in. The
blueprint's primary model is Qwen2.5-Coder-7B-Instruct at Q4_K_M under llama.cpp, with the 1.5B as a low-memory
comparator. It asks for the GGUF digest, the runtime commit, the chat template and the quantization to be pinned, for
an 8k context, and for schema-constrained JSON, noting that llama.cpp supports only a subset of JSON Schema.

This project's one machine is an Apple M1 with 8 GB of memory, half the blueprint's minimum. llama.cpp 0.8.0 (build
b11960, commit `8642541b2`) is installed from Homebrew and reports the M1's GPU with 5,461 MiB of working memory. The
7B weights alone are about 4.7 GB, so the 1.5B (1.1 GB) comes first, as the blueprint's capacity comparator.

## Decision

**A model is pinned by everything that decides its replies.** A `LocalModelPin` names the GGUF file by source,
revision, size and SHA-256, its quantization and license, the llama.cpp build and the chat template digest the server
must report, the context size, and the temperature and seed. The model ID is the readable name and quantization
plus a digest of the whole pin, so changing any part is a different model, and therefore a distinct run (ADR 0014).
The weights are downloaded by the user, checked by size and SHA-256 before a server may load them, and never
redistributed.

**The server is llama.cpp's own, started and checked by us.** `LlamaServer` starts `llama-server` on the checked
weights with one slot, the pin's context, every layer on the GPU and memory fitting off, so where the model runs, and
so its arithmetic, does not depend on what else the machine is doing. It listens on a UNIX socket in a fresh
directory only this user can open, never on a TCP port, and runs offline with an environment cut to `PATH`, `HOME`
and `TMPDIR`, so no `LLAMA_ARG_*` variable can change its settings. Before a decision is asked, the server must report
the pin's build, chat template digest, context size, weights path, alias and one slot; any difference stops it.
Leaving the block stops the server's process group and removes its directory.

**The adapter believes only what it measures.** Tokens are counted by the server: it applies the chat template, then
tokenizes the result, which matched the billed prompt tokens exactly in every measurement. The schema is sent as a
JSON-schema response format, which llama.cpp compiles to a grammar; it shapes the reply and adds no prompt tokens.
Decoding uses the pin's temperature and seed with the prompt cache off. A server that cannot be reached, or answers
503 or 429, did not process the request, so ADR 0014 retries it inside the reservation; any other refusal is raised
without the server's words, which may echo the prompt.

**A grammar can only enforce what the schema says, so the schema says it.** The first measurement (below) showed
the model, held to the general schema, breaking rules that lived only in validators. Two changes followed:

1. Probe arguments are one closed variant per recipe (`alone` takes only the victim, `pair` an order, `restore` an
   order and a required handle) and submissions one per claim level (a mechanism claim requires a handle; an order
   witness has none). ADR 0013's types keep their attribute names through read-only properties.
2. Each call is asked with **the job's schema**: the general schema narrowed to the handles issued to the job. The
   victim becomes a constant, an order an enum of the other issued tests no longer than their number, and state
   handles, spans and receipts enums of those issued so far. Variants needing a handle the job lacks are left out,
   and so are actions left with no variant. Narrowing only removes choices; the registry still checks every reply,
   and "no test twice in an order" stays a validator, because llama.cpp's grammars cannot express unique items.

**A smoke check qualifies a model at the boundary before any job relies on it.** `ow model-smoke` asks five
synthetic cases twice each through a throwaway ledger and the registry, and records the accepted replies, whether
repeats agree, tokens, latency and server memory. It does not grade the choices.

## Measured

[ACTUAL RESULT] With the 1.5B on the M1 ([results](../../results/model-smoke/README.md)): 0/10 replies accepted
under the general schema, 0/10 with one variant per recipe (the victim inside the order), and 10/10 with the job's
schema; replies were identical when repeated; prompts near the 6,656-token input cap took about 14 s, short ones about
2 s. On the GPU the model processes about 548 prompt tokens and generates about 40 tokens a second; on the CPU, 63
and 6.

## Consequences

- CI never runs a model. Every commit tests the adapter against a fake transport and the launcher against a stand-in
  server script of our own, including servers that stall, exit, hang, report another build or send oversized answers.
- A request with a long prompt costs the GPU most of its time; the context pack, not this boundary, decides how much
  source reaches a prompt.
- The 7B waits for a memory measurement on this machine. The pin, the launcher and the smoke check apply to it
  unchanged.
- Not decided here: the agent's own prompt templates, the controller loop, and a hosted adapter. The smoke's system
  text is a fixture for the check, not the agent's prompt.

## Amendments

- **2026-12-17: the 7B is pinned, and the fixed policy stays the default.** Qwen2.5-Coder-7B-Instruct Q4_K_M is the
  second pin, under the same runtime build, chat template, context and decoding. The launcher and the smoke check needed
  no change. [ACTUAL RESULT, development cases]
  - **Memory:** it fits on the M1's GPU with 4,763 MiB of buffers. At the decision boundary, 10/10 replies were
    accepted, at about six times the 1.5B's latency ([model smoke](../../results/model-smoke/README.md)).
  - **In the job loop** ([results](../../results/job-loop-models/README.md)), on the 8 of 32 incidents that reach a
    model, it made the fixed policy's three verified mechanism claims. The 1.5B made none of them. The 7B used more
    restores than the fixed policy, about 21 minutes of inference, and found nothing the policy had missed.
  - **On this 8 GB machine,** replays took a median of 2.8 times as long with the 7B loaded as with the 1.5B, and two
    jobs that never reach a model closed on timeouts.
  - **Repeatability:** temperature 0 and a fixed seed gave the same reply to the same prompt, 16 of 16. The prompt holds
    each replay's wall time, though, and changing only those times changed 4 of the 1.5B's 80 first choices
    ([#108](https://github.com/professor3333/OrderWitness/issues/108)).
