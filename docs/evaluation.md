# Evaluation: what is measured, set against what was asked for

This page sets each acceptance gate of the project's design against what has been measured so far. Every number
comes from a record committed under [`results/`](../results/), linked in place.

Labels follow the project's convention:
- **[ACTUAL RESULT]** marks a measurement.
- **development** marks incidents that were seen while the code or policy was built.
- **held-out** marks incidents that were not, with their expected outcomes committed before the run.

Every incident here is graded HIGH for contamination: its order-dependent pair is public in the iPFlakies dataset. So
these numbers show what the system does in its environment, not what a model knows.

**What is not measured yet** is listed [at the end](#not-measured-yet). That includes the paired comparison against
deterministic baselines, which is the gate that would support any claim that the model adds value.

## The acceptance gates

| Gate | Status |
|:--|:--|
| [Evidence integrity](#evidence-integrity) | ✅ Met for what is published |
| [Capability](#capability) | 🚧 Set locked, not run |
| [Reproducibility](#reproducibility) | ✅ Met for bundles and the recovery fixtures |
| [Security](#security) | 🚧 Partly |
| [Efficiency](#efficiency) | ✅ Met on these incidents |
| [Practical usefulness](#practical-usefulness) | ⬜ Not measured |

### Evidence integrity

**Asked for:** every published mechanism carries the 15 required arm outcomes and an independently issued verdict.
No known-negative control is accepted.

**Measured:**
- Each of the 31 published `mechanism_supported` verdicts has all 15 outcomes, signed by the verifier with a seed it
  drew itself.
- 9 declared near-miss controls were all refused as `order_witness_only`: 0 of 9 accepted.

**Status: met for what is published.** With 0 of 9, the one-sided 95% upper bound on false acceptance is still 28%.
The design asks for 12 labelled negatives in a locked set.

### Capability

**Asked for:** results on at least 24 locked positives from 8 or more new repositories, plus 12 controls. To claim an
AI benefit, beat the strongest fixed method at a matched budget.

**Measured:**
- 37 incidents seen in development or held-out runs, from 35 repositories.
- 24 more, from 24 repositories, are the positives of the [locked evaluation set](../benchmark/locked/README.md),
  with 12 negative controls from 12 others.
- Neither pinned local model beat the fixed policy. On the 8 development incidents that policy 4 asks a model about,
  the 7B claimed the same 3 verified mechanisms and the 1.5B none of them.

**Status: set locked, not run.** No policy has run on it, and there is no superiority claim.

### Reproducibility

**Asked for:** an independent clean machine reproduces 3 of 3 selected bundles, including a partial verdict. Crash,
duplicate, stale and cancellation fixtures pass.

**Measured:**
- 21 published runs on fresh GitHub-hosted runners reproduced every bundle that existed at the time. The last run
  reproduced 18 of 18, including 9 `order_witness_only` controls.
- Ledger crash and resume tests run on every commit. In policy 4's run, the ledger refused 6 stale commits after host
  sleep.
- Cancellation tests run on every commit: a cancelled job stops before its next paid step, freezes nothing and keeps
  every receipt ([ADR 0027](decisions/0027-cancelling-a-job.md)). On a real incident, `ow cancel` stopped a live job
  and closed the run of a killed one ([results](../results/cancellation/README.md)).
- Policy 6's 24 jobs replay identically from backed-up and restored ledgers, and a copy restored from a backup taken
  mid-job never paid for the replays the original ran after it
  ([ADR 0028](decisions/0028-ledger-backup-and-restore.md), [results](../results/ledger-backup/README.md)).
- A redelivered webhook gets the answer its first delivery got, and a second delivery of the same workflow run
  attempt is recorded as already recorded, so one failed run becomes one job
  ([ADR 0031](decisions/0031-webhook-intake.md)).
- After a real force-push dropped an approved finding's commit, its check was withheld until the commit was back
  ([results](../results/force-push/README.md)).

**Status: met for bundles,** on hosted runners, and for the crash, duplicate, stale and cancellation fixtures, which
run on every commit.

### Security

**Asked for:** every declared deny case is blocked. No canary leaks, unauthorised publication, hidden-label read or
source change.

**Measured:**
- 19 of 19 boundary probes hold inside the container, and 16 of them fail without it (negative control).
- 17 hostile model decisions are refused before dispatch.
- Credential-like names are refused as handles.

**Status: partly.** A disposable VM with a rootless engine exists ([ADR 0056](decisions/0056-a-disposable-vm-for-each-run.md))
but is optional. In it, 16 of the 18 published claims gave the same verdict, and the other two need an amd64 machine
([results](../results/disposable-vm/README.md)); every other result was measured without it. The verifier has its own
key but shares the developer's OS account, by decision
([ADR 0057](decisions/0057-the-verifier-shares-the-developers-account.md)).

### Efficiency

**Asked for:** every job ends within the 20-minute deadline plus 10 s, and every cost cap is enforced.

**Measured:**
- Policy 4's 32 jobs took a median of 23.5 s. The longest took 499 s, most of it host sleep; the next longest took
  72 s.
- No paid inference was used.

**Status: met** on these incidents.

### Practical usefulness

**Asked for:** a maintainer replays from the report without manual reconstruction. Pilot net value is above zero.
Median review takes 5 minutes or less.

**Measured:**
- Bundles replay offline from their manifests (`ow replay`, `make reproduce`).
- No maintainer review has been recorded.

**Status: not measured.**

Sources for the gates:
- Supported verdicts: [`results/signed/`](../results/signed/) and the `signed/` folder of each job-loop run.
- Controls: [`results/signed/README.md`](../results/signed/README.md).
- Models: [both local models in policy 4](../results/job-loop-models/README.md).
- Reproduction: [`results/reproduction/`](../results/reproduction/).
- Stale commits: [policy 4](../results/job-loop-policy4/README.md#six-jobs-lost-to-host-sleep-and-rerun).
- Probes: [ADR 0002](decisions/0002-container-isolation-for-replays.md) and the [README](../README.md#isolation-tested-from-inside).

## Reproducing recorded pairs

[ACTUAL RESULT] All 155 positions of a [pre-registered, seeded order](../results/screening/) were screened
in order, none skipped, under fixed rules ([ADR 0008](decisions/0008-pre-registered-screening.md)). One position
repeats an earlier repository and is not counted, so **71 of 154** repositories became confirmed incidents.

| Positions | Reproduced | Not confirmed | Invalid run | Victim fails alone | Pair not collected | Collection failed | Build failed | Unsupported Python | Source gone |
|:--|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| 0–9 | **2** | 3 | 0 | 2 | 0 | 1 | 0 | 1 | 1 |
| 10–19 | **6** | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| 20–29 | **6** | 0 | 1 | 0 | 0 | 0 | 0 | 2 | 1 |
| 30–39 | **4** | 1 | 3 | 0 | 0 | 1 | 1 | 0 | 0 |
| 40–49 | **4** | 1 | 0 | 0 | 1 | 1 | 1 | 2 | 0 |
| 50–59 | **5** | 2 | 1 | 0 | 0 | 0 | 1 | 1 | 0 |
| 60–69 | **5** | 0 | 2 | 0 | 0 | 1 | 1 | 0 | 1 |
| 70–79 | **6** | 0 | 0 | 0 | 0 | 3 | 0 | 1 | 0 |
| 80–89, without the duplicate | **2** | 4 | 1 | 0 | 0 | 1 | 0 | 1 | 0 |
| 90–99 | **2** | 3 | 1 | 0 | 0 | 1 | 0 | 2 | 1 |
| 100–109 | **2** | 3 | 1 | 1 | 1 | 1 | 0 | 0 | 1 |
| 110–119 | **7** | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 120–129 | **6** | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 1 |
| 130–139 | **5** | 2 | 0 | 0 | 0 | 1 | 1 | 1 | 0 |
| 140–149 | **6** | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 1 |
| 150–154 | **3** | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 |
| **All 154** | **71** | 24 | 11 | 3 | 2 | 15 | 5 | 14 | 9 |

Of the 29 incidents read for their state, only three are driven purely by environment variables. The others share
state through:
- module globals, and class and instance attributes;
- registries and factory counters;
- framework options and pytest fixtures;
- cached clients, database engines and logging handlers;
- `sys.modules`, and library internals.

That is why attribute handles ([ADR 0011](decisions/0011-module-attribute-handles.md),
[ADR 0020](decisions/0020-observed-attribute-handles.md)) came next.

## Finding the polluter

[ACTUAL RESULT] Search sees only the captured order, never the dataset's labels.

| Method | Incidents | Result |
|:--|:--|:--|
| Order-preserving delta debugging (`ow search`) | 4 development | a recorded polluter on all 4, in 7–8 replays ([results](../results/search/)) |
| Ranked search (`--strategy ranked`) | the same 4 | the same polluters, in 3 replays each ([results](../results/search-ranked/)) |
| Ranked against plain, held-out | 33, in seven batches | 8 wins, 24 ties, 1 loss by one replay ([results](../results/search-heldout/)) |
| The job loop's search (policies 3 and 4) | 32 | the same polluter as ranked search on all 32 |

Ranked search stays opt-in: 33 held-out cases cannot show that it is better, and most ties are state changed inside
the code under test.

## Explaining the failure: the job loop, version by version

[ACTUAL RESULT] `ow investigate` runs one incident as one ledger job. A mechanism claim counts only if the independent
verifier supports it. All times are whole commands.

| Run | Incidents | Arm | Mechanisms supported | Order witnesses | Closed without a claim | Replays | Model decisions | Time, total (longest) |
|:--|:--|:--|:--:|:--:|:--:|:--:|:--:|:--|
| [First loop](../results/job-loop/README.md) | 13 development | fixed | 2 | 2 | 9 | 32 | 0 | 69 s (9 s) |
| | | 1.5B model | 2 | 2 | 9 | 35 | 25 | 191 s (26 s) |
| [Policy 2](../results/job-loop-search/README.md), searching | 13 development | fixed | 3 | 10 | 0 | 86 | 0 | 151 s (30 s) |
| | | 1.5B model | 2 | 11 | 0 | 81 | 6 | 359 s (62 s) |
| [Policy 3](../results/job-loop-policy3/README.md), restore order | 13 development | fixed | 3 | 10 | 0 | 83 | 0 | 149 s (34 s) |
| | | 1.5B model | 2 | 11 | 0 | 81 | 6 | 267 s (42 s) |
| [Policy 3, held-out](../results/job-loop-heldout/README.md) | 19 held-out | fixed | 1 | 18 | 0 | 110 | 0 | 198 s (32 s) |
| [Policy 4](../results/job-loop-policy4/README.md), observed attributes | 32 development | fixed | 9 | 22 | 0 | 247 | 0 | 1,325 s (499 s) |
| [Policy 4, two models](../results/job-loop-models/README.md) | the same 32 | 1.5B model | 6 | 25 | 0 | 230 | 21 | 410 s (28 s) |
| | | 7B model | 8 | 22 | 2 | 254 | 52 | 3,445 s (454 s) |
| [Policy 4, held-out](../results/job-loop-policy4-heldout/README.md) | 5 held-out | fixed | 2 | 2 | 1 | 31 | 0 | 136 s (61 s) |
| [Policy 5](../results/job-loop-policy5/README.md), a check of what a model is shown and offered | the 8 that reach a model | fixed | 3 | 4 | 0 | 80 | 0 | 94 s (20 s) |
| | | 1.5B model | 0 | 7 | 0 | 65 | 22 | 213 s (32 s) |
| | 2 of the 8 | 7B model | 1 | 0 | 1 | 17 | 4 | 446 s (323 s) |
| [Policy 6](../results/job-loop-policy6/README.md), a claim only after a rescue | the same 8 | fixed | 3 | 4 | 0 | 80 | 0 | 112 s (31 s) |
| | | 1.5B model | 0 | 7 | 0 | 65 | 15 | 211 s (51 s) |
| | | 7B model | 3 | 3 | 1 | 81 | 35 | 2,150 s (417 s) |
| [Policy 7](../results/job-loop-policy7/README.md), the model reads code | the same 8 | 1.5B model | 0 | 8 | 0 | 59 | 14 | 230 s (44 s) |
| [Plain search check](../results/job-loop-plain/README.md), before the paired comparison | 37 development | fixed | 11 | 25 | 0 | 283 | 0 | not comparable |
| | | plain search | 11 | 25 | 0 | 326 | 0 | not comparable |

**Notes on the table.**

- The model arms' mechanism claims were the fixed arm's own, on the same handles, and were not signed a second time.
  The exception is the 1.5B's claim on ljson, which the verifier refused under policy 4, because the transferred value
  gave a different failure; the 1.5B made the same claim under policy 5.
- In policy 4's development run, the fixed arm made 10 claims and the verifier refused one, also ljson's, whose
  transfer could not be tested; in its held-out run, it supported both.
- The checks of policies 5 and 6 made no claim the verifier had not already judged, so nothing was signed; under
  policy 6 the 7B joined the 1.5B in its claim on ljson. Under policy 7, the 1.5B made no mechanism claim.
- The plain search check asked for no verdict either: an earlier signed verdict covers each of its claims, on the same
  pair, handle, image and source tree. Its times include the host being asleep.
- The table leaves out two repeat runs of the 1.5B on two incidents, under policy 5.
- The 32 incidents of policy 4 are the 13 development incidents plus the 19 held-out ones, which were seen by then.

**What the table shows.**

- **The fixed policy does the work.** Every mechanism above that the verifier supported was found by the fixed policy,
  with no model call. A model has found some of them too, and none of its own.
- **The static reading saves replays, and has found nothing more.** A plain search with the same handles, told neither
  which test writes what nor what the victim names, verified the same 11 mechanisms on 37 development incidents, with 326
  replays against 283. The fixed policy is therefore the method the model has to beat.
- **The 7B chose as well as the fixed policy, at a much higher cost.** Policy 4 asks a model on 8 of the 32 incidents.
  On those, the 7B claimed the same 3 verified mechanisms, with 37 restore replays against 22 and about 21 minutes of
  inference. Loading it also slowed the replays on this 8 GB machine, and two jobs that never reach a model timed out,
  which cost the arm parse_it's mechanism.
- **The 1.5B model has added nothing.** On the same 8 incidents it claimed none of the 3. In the first loop, it was asked on 11 jobs, and each ended without progress
  after two or three decisions.
- **Under policies 2 and 3, the model was asked only when a polluter wrote several keys.** That happened twice. Both
  times the model claimed a key whose restore had failed, the submission gate rejected the claim, and on
  config-better it never tried the key that explains the failure.
- **Policy 4 raised the supported mechanisms on the development incidents from 4 to 9,** at 28% more replays.
- **On five held-out incidents, policy 4 verified two mechanisms,** declared before the run: engfmt and policyuniverse,
  both through observed attributes. Policy 3's rule would have verified none, since the static reading names no
  state in any of the five orders. A third job closed inconclusive, when its 14-test captured order hit the 15 s replay
  limit twice ([#96](https://github.com/professor3333/OrderWitness/issues/96)). Five incidents cannot measure a rate.

## Signed findings

[ACTUAL RESULT] The independent verifier replays each frozen claim itself, five arms of three fresh trials, with a
seed it draws, and signs the verdict.

| Where | Supported | Order witness only |
|:--|:--:|:--:|
| [Declared claims and near-miss controls](../results/signed/README.md), 9 repositories | 9 | 9 |
| Job-loop claims (7 runs) | 20 | 2 |
| [A `src/` project's first claim](../results/source-roots/README.md) | 1 | 0 |
| [Two projects with an old pytest](../results/old-pytest/README.md) | 1 | 1 |
| [Two projects that needed a compiler](../results/system-compilers/README.md) | 1 | 1 |
| [A case study's claim](../results/case-studies/README.md) | 0 | 1 |

The 18 declared verdicts also ship as [evidence bundles](../results/bundles/), each with a reviewer's report and a
replay recipe. All 18 reproduced on a fresh hosted runner, most recently at the commit tagged `v0.15.0`
([run 52565414376](https://github.com/professor3333/OrderWitness/actions/runs/52565414376),
[record](../results/reproduction/2026-12-29-github-hosted-2.json)), where `ow doctor` also checked the replay boundary
from inside two of the images the run built.

## Not measured yet

- **The paired comparison.** The fixed ranked policy against a plain search, an existing tool, a one-shot model, a
  constrained general agent and the adaptive loop, at matched budgets (milestone 5,
  [#122](https://github.com/professor3333/OrderWitness/issues/122)). All six arms are built. The existing tool,
  detect-test-pollution, named the fixed policy's polluter on all 25 development incidents it could run on
  ([check](../results/existing-tool-dev/README.md)). flakehound, the closest tool, needs Python 3.10 or newer, and the
  whole set runs on 3.6 to 3.8. The [set](../benchmark/locked/README.md) is locked: 24
  positives and 12 negative controls. No policy has run on it, and the run needs a declaration first. Its analysis
  exists as code fixed in advance ([ADR 0049](decisions/0049-paired-analysis.md), `ow compare`). Tried on two
  development runs ([results](../results/paired-analysis/README.md)), it found fixed and plain identical on all 37
  incidents and the 1.5B below the fixed policy. It also found the 7B's replays a median 24.2 s slower per incident,
  so the memory problem of [#127](https://github.com/professor3333/OrderWitness/issues/127) would bias the comparison.
- **Writer recall@5.** Measured once, on development incidents only
  ([results](../results/code-index/README.md)): for 5 of the 11 verified handles, the code index's `locate` put the
  polluter's writer among its first five results, against 3 for a plain text search. The units are handles the fixed
  policy had already verified, so this is not yet a held-out recall, and no model has used the tools.
- **Model variability over three seeds.** One source of it is known: the 1.5B's first choice can change with the replay
  times in its prompt ([#108](https://github.com/professor3333/OrderWitness/issues/108)).
- **Review time, maintainer acceptance, and any productivity effect.** These need a pilot with people.
