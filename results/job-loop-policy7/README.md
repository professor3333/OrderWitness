# Job policy 7: the 1.5B with `locate` and `read`

[ACTUAL RESULT, 2026-12-22, development incidents] `ow investigate --reads-code` with job policy 7
([ADR 0030](../../docs/decisions/0030-a-model-that-reads-code.md)), which offers the model the code index's `locate`
and `read` tools ([ADR 0029](../../docs/decisions/0029-code-index.md)) beside policy 6's restores and claims. The
expected outcomes, and the rule they decide, were committed in [`DECLARED.md`](DECLARED.md) and pushed before any job
ran. The jobs ran at `1899bd2`, the commit the declaration moved to before the first job (it says why).

**All three declared expectations held, so the decision rule keeps policy 6 as the model policy.** With the tools, the
1.5B verified no mechanism, as without them. The 8 incidents are development cases, all graded HIGH for contamination
([benchmark index](../../benchmark/public/README.md)), so this says nothing about held-out incidents.

## Against the declaration

| Expected | Result |
|:--|:--|
| 1. The 1.5B verifies no mechanism with the tools either | **Held.** It made no mechanism claim: every job closed with the model's order-witness claim. Policy 6's one claim not supported, on ljson, is not made. |
| 2. It locates or reads on at least 4 of the 8 jobs | **Held, exactly:** 4 located, and 1 of them read. |
| 3. At most 73 replays | **Held:** 59, against policy 6's 65. |
| Decision rule: at least 1 verified mechanism at no more than 65 replays | **Not met.** Policy 7 does not become the product's model policy for the 1.5B. |

## The jobs

Claim, replays, model decisions, the model's tool calls and whole-command time, with policy 6's run of the same model
on the same images and trees in brackets ([results](../job-loop-policy6/README.md)).

| Incident | Claim | Replays | Decisions | Tool calls | Time |
|:--|:--|--:|--:|:--|--:|
| `wcraas_common-env` | order witness | 4 (5) | 3 (2) | located the writer of `COTTONTAIL_HOST`, read 1 line of it | 42 s (24 s) |
| `ljson-delete` | order witness | 9 (10) | 1 (2) | none | 32 s (51 s) |
| `vcdriver-config` | order witness | 7 (8) | 1 (2) | none | 24 s (33 s) |
| `config-better-xdg-cache` | order witness | 10 (11) | 2 (2) | located a reader of `XDG_DATA_HOME` | 23 s (22 s) |
| `chuda-verbose` | order witness | 8 (9) | 1 (2) | none | 16 s (20 s) |
| `epsagon-python-disable` | order witness | 9 (10) | 1 (2) | none | 29 s (27 s) |
| `terrascan-failures` | order witness | 5 (5) | 2 (1) | looked for writers of `Rules.rules`, found none | 20 s (12 s) |
| `webssh-maxconn` | order witness | 7 (7) | 3 (2) | looked for a writer with a pasted handle line, found none; restored `clients`, still failing | 44 s (22 s) |
| **Total** | 0 mechanisms | **59 (65)** | **14 (15)** | 4 locates, 1 read, 1 restore | 230 s (211 s) |

- **The 6 replays saved are restores not made.** Under policy 6 the 1.5B restored one handle on 7 of the 8 jobs; here
  it restored one, on webssh, which did not rescue the victim, so policy 6's rule never offered a mechanism claim.
  Fewer restores is not better diagnosis. Under policy 6 its ljson restore of `test.data:data` did rescue the victim,
  and it claimed that handle, which the verifier refused (the transferred value gives a different failure). Here it
  made no restore on ljson, and so no claim the verifier could refuse.
- **The tools did not point it at the explaining state.** On config-better it looked up `XDG_DATA_HOME`, not
  `XDG_CACHE_HOME`, the key the verifier supports. On terrascan it looked for writers of `Rules.rules`, the signed
  control the victim does not need ([verdicts](../signed/heldout-declared.md)), not `jsonOutput`. On wcraas it found
  the polluter's write of `COTTONTAIL_HOST`, whose restore is known not to rescue the victim
  ([verdict](../search-heldout/wcraas_common-env.verify-host.json)), and claimed the witness without restoring it.
- **Tokens:** 19,635 input and 1,141 output, against 19,940 and 1,418. The 14 decisions took a median of 5.9 s each, at
  most 10.9 s.
- **Withheld:** no locate query or prediction shared a run of 24 or more characters with a line of a file its job read,
  so none was withheld. On webssh, the model pasted a handle description from its prompt into a query; it read no file.

## The machine and the lost job

One Apple M1 with 8 GB of memory, on AC power. The run started when the one-minute load average was 7.89; the load
measured before each job then ranged from 40 (the first job) down to 7. Jobs ran one after another, each after one
`ow collect` on its image. [`jobs.json`](jobs.json) has each job's start, time, load before and after, request and
reply digests, and the machine's swap and power at the start and end of each sitting.

**webssh was lost once, and run once more, as declared.** The laptop's lid was closed 7 s after the job began, and the
Mac slept for 599 s, past the job's 5-minute lease, so the ledger refused its next commit (`STALE`, exit 2). It reran in
a fresh ledger when the lid was open again. Both are kept: [`lost.json`](lost.json) names the lost attempt, and
`jobs.json` names the ledger each published job ran in.

## What is not published

Ledgers, model server logs, prompts and source lines, as the declaration says. Each decision's request and reply are
named by their SHA-256 in `jobs.json`.
