# Job policy 3 on held-out incidents: declared before the run

**Policy.** Job policy 3 ([ADR 0019](../../docs/decisions/0019-restore-order.md)) runs as merged at `d6e7db9`, with no
model, and does not change after this file is committed. The jobs run at the commit that adds this file, which
`jobs.json` names when the run is published.

**Incidents.** The 19 benchmark incidents from screening batches 3–6. None was used to develop the job loop or its
policies, which were measured on the 13 development incidents in `results/job-loop-search/` and
`results/job-loop-policy3/`:

anonapi-factory-sequence, authnzerver-create-user, clashogram-lang, coinbase-commerce-python-resource-map,
crom-auto-id, epsagon-python-disable, fissa-lowmemory, knack-parser-error, limitediterables-sleep, logx-plain-output,
metcli-met-request, multiindex-session-fixture, myr-base-shared-task, pydbvolve-load-config, pyMeterBus-debug,
sqs-polling-session, terrascan-failures, tokendito-settings, webssh-maxconn.

Each runs on its published recipe's image and source tree, under the default budget.

**What is reported for every incident,** whatever the outcome: the polluter found, the claim and its level, how the
job ended, replays paid and wall time. Every mechanism claim is signed by the independent verifier, or the
verifier's refusal is published.

**Expected outcomes.** Two predictions follow from the policy and from records already published:

1. **The polluter is the one ranked search found** (`results/search-heldout/*.ranked.json`) on all 19. A job narrows
   the order the same way.
2. **One mechanism claim at most, on clashogram (`env:LANG`).** The policy restores only environment keys that the
   static reading finds the polluter writing by name. Clashogram's polluter is the only one of the 19 with such a
   write. Its `env:LANG` mechanism was declared and signed before (`results/signed/heldout-declared-batch-6.md`). So
   the policy should claim it, and the verifier should support it. The other 18 should end as order witnesses.

Prediction 2 is a statement about coverage, not accuracy. On held-out incidents, the policy can explain only what the
static reading names, and that is one incident in 19. Mechanisms that act through module attributes or library
calls (crom, terrascan, pyMeterBus) are out of its reach.

No incident is dropped or rerun after its result is seen, except for an infrastructure failure (an engine or
container error, not a test outcome). Any rerun is reported with the failed attempt.
