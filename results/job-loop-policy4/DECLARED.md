# Job policy 4 on the development incidents: declared before the run

**Policy.** Job policy 4 ([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md), stage 3), as merged
at `47d812a`, with no model. It does not change after this file is committed. The jobs run at the commit that adds
this file, which `jobs.json` names when the run is published.

**Incidents.** The 32 incidents the job loop has seen. These are the 13 development incidents of
[`results/job-loop-policy3/`](../job-loop-policy3/), and the 19 of [`results/job-loop-heldout/`](../job-loop-heldout/),
which are development cases now that policy 3 has run on them. Each runs on its published recipe's image and source
tree, under the default budget, as policy 3's jobs did. No model arm runs.

**What is reported for every incident,** whatever the outcome:
- the polluter found;
- the attribute names the observing replay issued;
- the claim and its level, and how the job ended;
- the replays paid, and the wall time.

Every mechanism claim is sent to the independent verifier. Its verdict is published, including when it refuses
the claim.

## Expected outcomes

These follow from the policy, from policy 3's published jobs, from the stage 1 measurement
([`results/attribute-observation/stage-1/`](../attribute-observation/stage-1/)), and from the attribute checks
already published ([`results/attribute-handles/`](../attribute-handles/), [`results/signed/`](../signed/)). The
restore orders below were computed from policy 4's rule before the run.

1. **The polluter, the references and the search are policy 3's,** on all 32 incidents. Policy 4 changes nothing
   before the witnessed pair, except that the search keeps one more replay in reserve.
2. **On the 22 incidents whose pair named no attribute in stage 1, the claim is policy 3's**, at one replay more:
   - the four environment-key mechanisms (`parse_it-envvar`, `identixone-version`, `config-better-xdg-cache`,
     `clashogram-lang`);
   - order witnesses on the other 18.
3. **The four signed attribute mechanisms are reached.** Each named handle comes after the polluter's environment
   keys. The policy then claims the first handle whose restore rescues the victim:

   | Incident | Restores, in order | Expected claim | Replays (policy 3) |
   |:--|:--|:--|:--:|
   | `crom-auto-id` | `factory.auto_id_type` | mechanism `attr:cromulent.model:factory.auto_id_type` | 8 (6) |
   | `django-hug-camelcase` | `Settings._Settings__shared_state` | mechanism `attr:djhug.settings:Settings._Settings__shared_state` | 9 (7) |
   | `pyMeterBus-debug` | `g.debug` | mechanism `attr:meterbus.globals:g.debug` | 10 (8) |
   | `terrascan-failures` | `Rules.rules` (does not rescue), then `jsonOutput` | mechanism `attr:terrascan.terrascan:jsonOutput` | 7 (4) |

   The verifier is expected to support all four, as it did for the same handles declared by hand.
4. **ljson ends with a mechanism claim that the verifier refuses.** The first handle in its order is
   `attr:test.test_ljson_disk:data`. ADR 0011's check found that restoring `test.data:data` rescues the victim 3/3,
   but transferring it gives a different failure 3/3. The job can see only the restore, so it is expected to claim a
   `data` binding in 10 replays (8). The verifier is expected to return `order_witness_only`. That would be the job
   loop's first claim that the verifier refuses.
5. **vcdriver stays an order witness.** After its environment key, the job restores `attr:vcdriver.config:_config`.
   The published check gave a different failure 3/3 on that restore, so nothing rescues the victim: 9 replays (7).
6. **No expectation is declared for four incidents.** The stage 1 names were seen, but whether restoring them
   rescues the victim was never tested:
   - `chuda-verbose`: 2 names;
   - `cornice.ext.swagger-spec`: 1 name;
   - `epsagon-python-disable`: 5 names;
   - `webssh-maxconn`: 6 names.

   Each costs one replay per restore until one rescues or the list ends.

Replay counts assume that every reference holds on the first try, as all 32 did under policy 3. Under that
assumption, the expected total is 193 (policy 3's) + 32 observing replays + 7 attribute restores (crom, django-hug
and pyMeterBus 1 each, terrascan 2, vcdriver 1, ljson 1), plus 4–14 for the four incidents in point 6. That makes
236–246 replays.

**Stop rule (ADR 0020).** If fewer than two of the four signed attribute mechanisms in point 3 end as
verifier-supported claims, policy 3 stays the default and observation stays off.

No incident is dropped or rerun after its result is seen, except for an infrastructure failure (an engine or
container error, not a test outcome). Any rerun is reported with the failed attempt.
