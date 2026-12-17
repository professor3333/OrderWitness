# The two local models in job policy 4: declared before the run

**Policy.** Job policy 4 ([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md)), unchanged, with a
model. When the witnessed polluter leaves two or more state handles, each next decision is the model's: a restore of
that pair on a handle not yet tried, a submission or a stop. Each decision is paid for in the ledger and checked by
the registry before anything runs. The jobs run at the commit that adds this file.

**Arms.** Two, each in its own fresh ledger, the 1.5B first:
- `--model qwen2.5-coder-1.5b-instruct`, model ID `qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b`;
- `--model qwen2.5-coder-7b-instruct`, model ID `qwen2.5-coder-7b-instruct-q4_k_m@6aad284b296b`.

The model server runs for the whole of each job, so every replay of the 7B arm runs with the 7B loaded. The jobs
run under `caffeinate -i`, so the machine does not sleep. The fixed arm is not run again: policy 4's published
records ([`../job-loop-policy4/`](../job-loop-policy4/README.md)) are the comparison.

**Incidents.** The 32 development incidents of policy 4's run, on the same images (all 32 image IDs checked equal to
the published ones before this file was written), the same source trees and the default budget.

## Which incidents reach a model

Computed before the run, from the job's own rule for issuing handles (the environment keys the polluter writes in
the static reading) and the attribute names policy 4's published observing replays issued. A model is asked on 8
incidents. On the other 24, the polluter leaves at most one handle.

| Incident | Handles the polluter leaves | Policy 4's fixed arm |
|:--|:--|:--|
| `wcraas_common-env` | 3 environment keys | 3 restores, none rescues: order witness |
| `ljson-delete` | 6 observed attributes | 1 restore (`data`) rescues: mechanism claim, refused by the verifier (`order_witness_only`) |
| `vcdriver-config` | 1 environment key, 1 observed attribute | 2 restores, none rescues: order witness |
| `config-better-xdg-cache` | 3 environment keys | 1 restore (`XDG_CACHE_HOME`): mechanism, supported |
| `chuda-verbose` | 2 observed attributes | 2 restores: mechanism `DEFAULT_LOGGER_CONFIG`, supported |
| `epsagon-python-disable` | 5 observed attributes | 5 restores, none rescues: order witness |
| `terrascan-failures` | 2 observed attributes | 2 restores: mechanism `jsonOutput`, supported |
| `webssh-maxconn` | 6 observed attributes | 6 restores, none rescues: order witness |

The fixed arm spent 22 restore replays on these 8 incidents.

## Expected outcomes

1. **On the 24 incidents that do not reach a model, each arm repeats the fixed arm**: the same steps, claim and
   replay count, with no decision paid. Only the policy hash differs, because it names the model.
2. **wcraas, vcdriver, epsagon and webssh end as order witnesses in both arms**, whatever the model chooses. The
   fixed arm restored every handle on them and none rescued the victim.
3. **No arm can verify more than the fixed arm, except on ljson.** A supported mechanism is reachable on
   config-better, chuda and terrascan. On ljson, five observed names were never restored, and whether any rescues the
   victim is unknown. So each model arm ends with at most the fixed arm's 9 supported mechanisms on the 32, plus any
   on ljson. It ends with fewer if the model submits an order witness, stops or stalls before restoring the handle
   that rescues the victim. The most a model can save is restore replays.
4. **The 1.5B is expected to verify fewer than the fixed arm's three on these 8.** Under policies 2 and 3 it was
   asked only on wcraas and config-better. On config-better it restored one key, then claimed a mechanism on a key
   whose restore had failed, which the submission gate refused, and then claimed an order witness. **No expectation
   is declared for the 7B.**

## What is reported

For each arm and each of the 8 incidents:
- the decisions paid, and the replies the registry accepted or refused, with their codes;
- the handles restored, in order;
- the claim, and the verifier's verdict;
- the replays, and the wall time.

For each arm: the supported mechanisms on all 32, the restore replays on the 8 against the fixed arm's 22, the share
of replies accepted, the decision latency (p50 and p95), the total wall time, and the system's swap in use before and
after.

**The verifier.** A model's mechanism claim on the same pair and handle as a claim the verifier already supported or
refused in policy 4's fixed arm is not verified again, as for the model arms of policies 2 and 3. Any other mechanism
claim goes to the independent verifier, and its verdict is published, including a refusal.

No job is dropped or rerun after its result is seen, except for an infrastructure failure: an engine or container
error, a model server that fails to start, or a ledger that refuses stale commits after the host slept. Any rerun is
reported with the failed attempt. A replay that hits the 15 s limit is a result, not an infrastructure failure.

## Amendment, 2026-12-17, before the rerun

**The first attempt's records are lost.** The 1.5B arm ran at `466c9c9` from 03:29:11 to 03:39:12 UTC. All 32 jobs
exited 0, and its outcomes were read. The 7B arm started right after it and was interrupted: the shell waiting on it
was killed at 03:49:47 UTC. How many of its jobs had finished is unknown, and none of its outcomes was read. The
machine restarted at 04:51 UTC, which cleared the temporary directory holding both arms' ledgers, receipts, reports
and candidates. What killed the shell is not known. The system kept no memory-kill or crash report for that time.

**Both arms are rerun in full.** Lost records are not among the failures listed above, so this adds one. The published
results are made from those records, and the verifier needs a job's candidate file. Each arm gets a fresh ledger, the
1.5B first, and the jobs run at `466c9c9`, as declared. Nothing else in the declaration changes.

**The 1.5B arm's outcomes are already known.** [`first-attempt.json`](first-attempt.json) holds what its printed
output shows: each job's claim, stop and wall time, and on the 8 incidents the model was asked on, its paid
decisions, replays and steps. It claimed an order witness on config-better, chuda and terrascan, and a mechanism on
ljson whose handle (`attr:test.data:data`) differs from the fixed arm's. So expectation 4 was met before the rerun,
and the rerun does not confirm it independently. The rerun is compared with this file job by job, and any difference
is reported. The rerun's outcome is the one that counts.

**If the machine fails again**, jobs that have written their report are kept, and the arm continues in the same ledger
from the first job without one. The records now go to a directory that survives a restart.
