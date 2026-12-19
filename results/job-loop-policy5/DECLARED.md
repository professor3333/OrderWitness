# Job policy 5: declared before the run

**What changed.** Job policy 5 ([ADR 0022](../../docs/decisions/0022-what-a-job-shows-its-model.md)) makes two changes
to what a job gives its model: a prompt no longer says how long a replay took, and a restore or a mechanism claim may
name only a handle the witnessed polluter writes or was seen to change. The fixed policy chooses as under policy 4.

**What this run is for.** It checks that both changes do what they say on real incidents. It is not a new comparison
of the models with the fixed policy. Policy 4's run already made that, and these are the same development incidents.

## Arms

Each arm has its own fresh ledger. The jobs run one after another, at the commit that adds this file, under
`caffeinate -i`, with the default budget.

| Arm | Incidents | Why these |
|:--|:--|:--|
| `fixed` | the 8 that reach a model | the fixed policy must not have changed |
| `1.5b` | the same 8 | the prompts and schemas of every asked job |
| `1.5b-2`, `1.5b-3` | terrascan, epsagon | the two incidents where replay times changed the 1.5B's first choice |
| `7b` | vcdriver, config-better | the only two whose jobs issue environment keys of other tests (6 and 2 of them), and where the 7B restored them |

The 8 are `wcraas_common-env`, `ljson-delete`, `vcdriver-config`, `config-better-xdg-cache`, `chuda-verbose`,
`epsagon-python-disable`, `terrascan-failures` and `webssh-maxconn`. The images are the published ones: all image IDs
were checked equal to policy 4's before this file was written. Each job is preceded by one `ow collect` on its image,
so that no replay pays for a cold container start.

The other 24 development incidents reach no model, and the 7B is not run on the other 6, so this run says nothing new
about either.

## Expected outcomes

1. **The fixed arm repeats policy 4's fixed arm on all 8:** the same steps and outcomes, the same claim and the same
   number of replays.
2. **Fresh runs ask the same things.** On terrascan and epsagon, the three runs of the 1.5B send the same prompt under
   the same schema at every decision, by the request digest the ledger records, and get the same reply. This holds
   only while the replays before a decision have the same outcomes, so a job with a replay that timed out in one run is
   reported and left out of the comparison.
3. **No restore and no mechanism claim, in any arm, names a handle the polluter does not write** or was not seen to
   change. Under policy 4, the 7B made 8 such restores on these two incidents.
4. **On vcdriver, the 7B makes at most 2 restores,** one for each handle the polluter leaves (policy 4: 8), and the job
   ends as an order witness, because no restore there rescues the victim. **On config-better it makes at most 3**
   (policy 4: 5).
5. **No expectation** is declared for what the 1.5B claims, or for whether the 7B claims `XDG_CACHE_HOME` on
   config-better again.

## What is reported

For each arm and incident: the claim, the replays, the decisions, the handles restored, and the wall time. Any
mechanism claim on a pair and handle the verifier has not judged before goes to the independent verifier, and its
verdict is published, including a refusal.

No job is dropped or rerun after its result is seen, except for an infrastructure failure: an engine or container
error, a model server that fails to start, lost records, or a ledger that refuses stale commits after the host slept.
Any rerun is reported with the failed attempt. A replay that hits the 15 s limit is a result.

Containers of an unrelated project run on the same engine during the run.
