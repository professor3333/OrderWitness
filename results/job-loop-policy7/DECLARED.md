# Policy 7 with the 1.5B: declared before the run

[PROPOSED, declared 2026-12-22] The measurement [ADR 0030](../../docs/decisions/0030-a-model-that-reads-code.md) asks
for, with the 1.5B. This file is pushed before the first job runs, and is not changed afterwards.

**Moved before any job ran.** This file was first pushed at 2026-12-22T04:00:19Z in commit `7c63bee`, on a branch
from `5faa260`. At 04:33Z, before any job had run, that branch was rebased onto the webhook listener and captured
incident work ([#153](https://github.com/professor3333/OrderWitness/pull/153),
[#154](https://github.com/professor3333/OrderWitness/pull/154)), so that `main` can be fast-forwarded to it. Every
commit's identity changed; this declaration, the policy's code, its tests and its prompts did not, apart from this
paragraph. The first push stays on GitHub unchanged as the branch
[`feature/policy-7`](https://github.com/professor3333/OrderWitness/tree/feature/policy-7); the moved one is
`feature/policy-7-reads-code`. The jobs run at the commit this file is now pushed with.

## Question

With `locate` and `read`, does the 1.5B verify more mechanisms than it did without them, at no more replays?

## Jobs

The 8 development incidents whose jobs reach the model under policy 6
([results](../job-loop-policy6/README.md)): `chuda-verbose`, `config-better-xdg-cache`, `epsagon-python-disable`,
`ljson-delete`, `terrascan-failures`, `vcdriver-config`, `wcraas_common-env` and `webssh-maxconn`. Each runs on the
image and tree policy 6's jobs ran on, after one warm-up `ow collect`, as then. Before this declaration, all 8 trees
and image IDs were checked equal to those of policy 6's ledger.

## The arm

- `ow investigate --model qwen2.5-coder-1.5b-instruct --reads-code`, at the commit this file is pushed with: policy 7,
  prompts `system/v4` and `task/v3`, the default budget, and the pinned model at temperature 0 with its pinned seed.
- Each job runs once, in one fresh ledger for the run. A job lost to the infrastructure (a container that never
  starts, or the host sleeping past the lease) is run once more in a fresh ledger, and both are kept. A replay past
  its 15 s limit is not the infrastructure's fault, and is not run again.
- A mechanism claim on a pair, handle, image and tree the verifier has already judged takes that verdict, as policy
  6's did. Any other goes through `ow freeze`, `ow-verifier verify` and `ow check`.

## Compared with

Policy 6's published jobs with the same model, on the same incidents, images, trees and budget: 0 verified
mechanisms, 1 claim not supported (ljson's `attr:test.data:data`), and 65 replays.

## Measured

For each job: the claim and its verdict, the restores, replays, decisions, locates and reads, and the input and
output tokens. In total: verified mechanisms, claims not supported, and replays, each against policy 6.

## Expected

- The 1.5B verifies no mechanism with the tools either.
- It locates or reads on at least 4 of the 8 jobs.
- The jobs take at most 73 replays: policy 6's 65, and at most one more restore each.

## Decision rule

As ADR 0030 says: policy 7 becomes the product's model policy only if it verifies more mechanisms than policy 6, with
the same model, at no more replays. For the 1.5B that means at least 1 verified mechanism and at most 65 replays. The
7B is measured under a declaration of its own when the machine has the memory for it
([#127](https://github.com/professor3333/OrderWitness/issues/127)).

## What is published

The job reports, with their step lines (handles, paths, qualnames, line ranges, and the model's locate queries and
predictions), the verdicts, and each job's time and load. Source lines are not published. The model writes the
queries and predictions, up to 200 characters each, and could copy code into them: one that shares a run of 24 or
more characters with a line of any file its job read is withheld and replaced by a marker, and the number withheld is
published. Ledgers, model server logs and prompts are not published.

## Disclosed beforehand

Before this declaration, policy 7 ran twice on a synthetic project of our own, as a smoke test. The first run showed
the 1.5B spelling a `locate` query as a state handle (`env:KEY`), which led to the fix that matches such a query by
the name it names. No development incident has run under policy 7.
