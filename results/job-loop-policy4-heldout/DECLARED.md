# Job policy 4 on held-out incidents: declared before the run

**Policy.** Job policy 4 ([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md), stage 4), with no
model. Its code is unchanged since the development run at `930fc92`
([`results/job-loop-policy4/`](../job-loop-policy4/README.md)), so each job is expected to carry the same policy hash,
`56e96469666674fe750827c47d1a57598d9182085c9b63570d69ad7d068ec11f`. Nothing in the policy changes after this file is
committed. The jobs run at the commit that adds this file, which `jobs.json` names when the run is published.

**Incidents.** The five benchmark incidents from screening positions 60–69:

engfmt-constants, l293d-force-selection, policyuniverse-expand, PyJsonFriendly-test-01, sporco-plot.

Screening confirmed their pairs, and the held-out search found their polluters
([seventh batch](../search-heldout/README.md#seventh-batch-2026-12-16)). Nothing else has run on them: no attribute
check, no mechanism check, no observing replay and no job. Their sources were not read for their state. Each runs on
its published recipe's image and source tree, under the default budget, as in the development run.

**Warm-up.** Before each job, `ow collect` runs once on the job's image and tree, outside the ledger. Collection
imports the test modules and runs no test, and its output is not evidence. The reason is sporco: its captured order
took 12.8–13.3 s warm, and 15.3–15.5 s on a cold container, past the 15 s replay limit.

**What is reported for every incident,** whatever the outcome:
- the polluter found;
- the attribute names the observing replay issued;
- the claim and its level, and how the job ended;
- the replays paid, and the wall time.

Every mechanism claim is sent to the independent verifier, and its verdict is published, including when it refuses
the claim.

## Expected outcomes

1. **The polluter is the held-out search's,** on all five. The job narrows the order the same way, and the static
   reading gives it no suspects, as it gave ranked search none.
2. **No environment key is restored.** The static reading finds no test writing an environment key by name before
   any of the five victims, so the job is issued none. Policy 3 would end all five as order witnesses. Under policy 4,
   a mechanism can come only from an attribute that the observing replay names.
3. **Replays: the search's, plus one observing replay, plus one per attribute restore.** If every reference holds on
   the first try, the floor is 34:

   | Incident | Search replays | Floor |
   |:--|:--:|:--:|
   | `engfmt-constants` | 3 | 4 |
   | `l293d-force-selection` | 5 | 6 |
   | `policyuniverse-expand` | 7 | 8 |
   | `PyJsonFriendly-test-01` | 6 | 7 |
   | `sporco-plot` | 8 | 9 |

   Each attribute restore adds one. If sporco's reference replay passes the limit, the policy replays it once, as it
   did for metcli in the development run, and that adds one more.
4. **No expectation is declared for the attributes.** These incidents were never observed, so which attributes, if
   any, get named, and whether restoring one rescues the victim, is unknown. For context only: in the development
   run, 10 of 32 pairs named an attribute, and 5 of those 10 ended as verified mechanisms. Five incidents cannot
   measure a rate.
5. **A claim on a test module's binding is refused.** If the job claims an attribute bound only in a module that the
   polluter's run never imports, such as one of the victim's test modules, the verifier is expected to return
   `order_witness_only` with invalid transfer trials (`donor_invalid`). That is the limit ljson showed in the
   development run.

## What the run decides

On its own, nothing: policy 4 passed its stop rule in stage 3, and five incidents cannot change that. The run shows
whether stage 3's behaviour carries over to incidents nobody inspected. If prediction 1, 2 or 3 fails, the job loop
has a defect, and it is investigated before any other policy change.

No incident is dropped or rerun after its result is seen, except after an infrastructure failure: an engine or
container error, or a host that slept past a job's lease. Any rerun is reported with the failed attempt. A replay
that passes the 15 s limit is not an infrastructure failure. The job handles it by its own rules, and its outcome
stands.
