# Job policy 6: declared before the run

**What changed.** Job policy 6 ([ADR 0024](../../docs/decisions/0024-claim-only-what-was-rescued.md)) offers a model a
mechanism claim only for a handle whose restore has rescued the victim in the same job, and the system prompt (now v3)
says so. The fixed policy chooses as under policy 5.

**What this run is for.** It decides whether policy 6 is the one to freeze for the paired comparison on the
[locked set](../../benchmark/locked/README.md). It uses only development incidents, and it is not a new comparison of
the models with the fixed policy.

## Arms

Each arm has its own fresh ledger. The jobs run one after another, at the commit that adds this file, with the default
budget. The arms run in this order: `fixed`, `1.5b`, `7b`.

All three arms run the same 8 incidents, the ones that reach a model: `wcraas_common-env`, `ljson-delete`,
`vcdriver-config`, `config-better-xdg-cache`, `chuda-verbose`, `epsagon-python-disable`, `terrascan-failures` and
`webssh-maxconn`. The image IDs were checked equal to those of [policy 5's run](../job-loop-policy5/README.md) before
this file was written. Each job is preceded by one `ow collect` on its image, so that no replay pays for a cold
container start.

## Expected outcomes

1. **The fixed arm repeats policy 5's fixed arm on all 8:** the same claim and the same steps and outcomes, except where
   a replay timed out in one run and not in the other.
2. **Every mechanism claim, in any arm, names a handle whose restore rescued the victim earlier in that job,** and none
   is refused for lacking a rescue. The schema allows nothing else, so a violation is a fault in the code.
3. **The 1.5B uses fewer than 22 decisions over the 8 jobs,** its count under policy 5, because 7 of those were refused
   claims.
4. **The 7B claims the three mechanisms it claimed under policy 4:** `XDG_CACHE_HOME` on config-better,
   `chuda.utils:DEFAULT_LOGGER_CONFIG` on chuda and `terrascan.terrascan:jsonOutput` on terrascan. It did not run on
   chuda or terrascan under policy 5.
5. **No expectation** is declared for ljson, where more than one handle's restore rescues the victim, or for when either
   model gives up.

## What the result decides

- If expectation 1 or 2 fails, there is a fault. It is fixed, and a new run is declared.
- If the 7B misses one of the three claims in expectation 4, and no replay timed out in that job, then policy 6 cost a
  mechanism. Policy 5 is then frozen for the comparison instead.
- Otherwise policy 6 is frozen.

A lower number of refused claims is not a result about either model, because the schema removed the choice.

## Conditions

The run starts only on mains power and when the load average over one minute is below 8. Another project's work shares
this machine: on 2026-12-19 it raised the load to about 190, and replays that take 4 seconds ran past 60. The load is
recorded before each job. A job is not stopped or rerun because the load rose during it, but the report says so.

## What is reported

For each arm and incident: the claim, the replays, the decisions, the handles restored and the wall time. Any mechanism
claim on a pair and handle the verifier has not judged before goes to the independent verifier, and its verdict is
published, including a refusal.

No job is dropped or rerun after its result is seen, except for an infrastructure failure: an engine or container
error, a model server that fails to start, lost records, or a ledger that refuses stale commits after the host slept.
Any rerun is reported with the failed attempt. A replay that hits the 15 s limit is a result.
