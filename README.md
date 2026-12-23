<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img alt="OrderWitness: find the earlier test that breaks yours, with evidence you can replay" src="docs/assets/banner-light.svg" width="100%">
</picture>

<p>
  <a href="https://github.com/professor3333/OrderWitness/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/professor3333/OrderWitness/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/professor3333/OrderWitness/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/professor3333/OrderWitness?include_prereleases&sort=semver"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="Guests tested: Python 3.6, 3.8 and 3.12" src="https://img.shields.io/badge/guests%20tested-Python%203.6%20%C2%B7%203.8%20%C2%B7%203.12-4B8BBE">
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue"></a>
  <a href="results/signed/README.md"><img alt="Verdicts: signed by an independent verifier" src="https://img.shields.io/badge/verdicts-independently%20signed-2ea44f"></a>
  <a href="https://github.com/professor3333/OrderWitness/actions/workflows/reproduce.yml"><img alt="Evidence reproduced weekly on a clean runner" src="https://github.com/professor3333/OrderWitness/actions/workflows/reproduce.yml/badge.svg?branch=main"></a>
  <img alt="Types: mypy strict" src="https://img.shields.io/badge/types-mypy%20strict-2A6DB2">
</p>

**[Quick start](#quick-start)** · **[Results](#results-at-a-glance)** · **[Evidence explorer](https://professor3333.github.io/OrderWitness/)** · **[How it works](#how-it-works)** · **[Status](#project-status)** · **[Evaluation](docs/evaluation.md)** · **[Architecture](docs/architecture.md)** · **[Design decisions](docs/decisions/)**

</div>

<br>

A test goes red in CI. You rerun it on its own and it passes. Something that ran **earlier** changed shared state, such
as an environment variable or a module-level value, and the green retry threw that evidence away.

**OrderWitness** replays the failure in disposable, locked-down containers until it can name the earlier test
responsible. Then it runs a controlled experiment to find which shared value made the difference, and has a separate
verifier sign the result. Every claim is backed by fresh-process trials that anyone can rerun.

<p align="center">
  <img alt="A terminal running OrderWitness on parse_it. ow investigate names the polluter and env:TEST_ENV with the fixed policy and no model in 5 replays. ow-verifier verify signs mechanism supported, with all five arms 3 of 3. ow export writes a bundle, ow replay reproduces it, and ow investigate --replay shows the job again from its ledger, paying nothing." src="docs/assets/demo-parse-it.svg" width="100%">
</p>

<sub>A real run on parse_it's recorded incident, recorded on 2026-12-23 with a throwaway verifier key. Each wait is
shortened, with the real time printed; long lines are cut. The recording and its renderer are in
[`docs/assets/`](docs/assets/), and a test keeps the picture equal to the rendering of the recording.</sub>

## Why OrderWitness

Tools that find the polluting test already exist. Which value it changed is the part a maintainer needs to fix the
test, and naming a value is easy to get wrong:

<table>
<tr>
<td width="33%" valign="top">

**Names the earlier test**<br>
Order-preserving delta debugging narrows the captured failing order to one polluter, one replay at a time, within a
fixed budget. It copes with tests that clean up the state, and reports interactions.

</td>
<td width="33%" valign="top">

**Tests the cause, not the coincidence**<br>
Restoring one value must rescue the victim. A sham restore must not. Transferring only that value into a clean run
must break it the same way. If any of the three fails, only the ordered pair is reported.

</td>
<td width="33%" valign="top">

**Evidence someone else accepts**<br>
The tool that proposes a cause can't accept it. A separate verifier with its own key replays every claim with its own
seed and signs the verdict. Bundles replay offline, and a fresh machine has reproduced every one.

</td>
</tr>
</table>

> [!IMPORTANT]
> Of the 27 real incidents read for their state, only **3** are driven purely by environment variables. The rest
> share state through module globals, class attributes, registries, caches and library internals. So OrderWitness
> also tests module attributes, by name, restored in place
> ([ADR 0011](docs/decisions/0011-module-attribute-handles.md)), and a job observes which ones the polluter changed
> ([ADR 0020](docs/decisions/0020-observed-attribute-handles.md)).

## Results at a glance

Order-dependent pairs recorded by the [iPFlakies](https://doi.org/10.5281/zenodo.6176417) dataset, replayed in their
**full repositories** on each project's own interpreter, inside isolated containers:

| What | Measured |
|:--|:--|
| Recorded pairs that reproduce as real incidents, in a [pre-registered screening order](results/screening/) | **71 of 154** repositories |
| Polluter found by the job loop's search, with no model call | **32 of 32**, every time the one ranked search found ([policy 4](results/job-loop-policy4/README.md)) |
| Failures explained by a mechanism the verifier supports, job loop, development incidents | **9 of 32** with observed attributes (policy 4), up from **4 of 32** (policy 3) |
| The same, held-out incidents declared before the run | **2 of 5** (policy 4, [results](results/job-loop-policy4-heldout/README.md)), where policy 3's rule explains none; **1 of 19** (policy 3) |
| Job claims the verifier refused | **1 of 12** from the fixed policy in policy 4's two runs (ljson: the transfer could not be tested) |
| Near-miss controls accepted as mechanisms | **0 of 8** ([signed](results/signed/README.md)) |
| Published bundles reproduced on a fresh GitHub-hosted runner | **16 of 16**, in the 14th published clean-machine run, at the 0.9.0 release commit, where `ow doctor` found nothing failed ([record](results/reproduction/2026-12-23-github-hosted-3.json)) |
| Container boundaries that hold, probed from inside the guest | **19 of 19**; 16 of them fail without isolation (negative control) |
| What a pinned local model added over the fixed policy | **nothing yet**: on the 8 incidents that reach a model, the 7B claimed the same **3 of 3** verified mechanisms, and the 1.5B **0 of 3** ([results](results/job-loop-models/README.md)) |

<sub>[ACTUAL RESULT, 2026-12-01 to 2026-12-19.] All incidents are public, so contamination is graded HIGH. "Development"
incidents were seen while the policy was built. The [evaluation page](docs/evaluation.md) sets every acceptance gate
from the design against these numbers, with the source of each, and lists what is not measured yet: above all, the
paired comparison against strong deterministic baselines. Every verdict, job, screened repository and reproduction
behind these numbers is listed in the [evidence explorer](https://professor3333.github.io/OrderWitness/), each linked to
its record.</sub>

<details>
<summary><b>The eight signed mechanisms, each with a near-miss control</b></summary>

<br>

Each claim was frozen by the controller, then replayed by the independent verifier: five arms of three fresh trials,
with a seed the verifier drew. Each repository also has a control, a near-miss handle that correctly ends as *order
witness only*.

| Repository | Shared state that broke the victim | Control that was refused |
|:--|:--|:--|
| [`naorlivne/parse_it`](docs/case-studies/parse_it.md) @ `886d7de` | `env:TEST_ENV` | `env:test_env` |
| [`identixone/identixone-python`](docs/case-studies/identixone-python.md) @ `232e5df` | `env:IDENTIXONE_VERSION` | `env:VERSION` |
| [`kade-robertson/config-better`](results/bundles/config-better-claim-XDG_CACHE_HOME/report.md) @ `c14638d` | `env:XDG_CACHE_HOME` | `env:XDG_CONFIG_HOME` |
| [`jounderwood/django-hug`](results/bundles/django-hug-claim-djhug.settings-Settings._Settings__shared_state/report.md) @ `778b16f` | a class-level shared-state dict | a class default with the setting's own name |
| [`cesar-rodriguez/terrascan`](results/bundles/terrascan-claim-terrascan.terrascan-jsonOutput/report.md) @ `fd4ca9d` | a module-level findings dict (held out) | a list the polluter also changes |
| [`ganehag/pyMeterBus`](results/bundles/pyMeterBus-claim-meterbus.globals-g.debug/report.md) @ `bc853aa` | a class flag (held out) | an untouched attribute on the same class |
| [`thegetty/crom`](results/bundles/crom-claim-cromulent.model-factory.auto_id_type/report.md) @ `98bb6be` | a setting on a module-level factory (held out) | a setting the polluter resets to its own value |
| [`mehdisadeghi/clashogram`](results/bundles/clashogram-claim-LANG/report.md) @ `5b8cc18` | `env:LANG` (held out) | `env:LANGUAGE`, which the victim sets again itself |

The [verdicts and public key](results/signed/) are published, and each verdict ships as an
[evidence bundle](results/bundles/) with a reviewer's report. The test suite checks every verdict and bundle on each
commit.

</details>

## Quick start

**Requirements:** [uv](https://docs.astral.sh/uv/), Python 3.12, and a Docker-compatible container engine (Docker
Engine, Docker Desktop or OrbStack).

Install the CLI from a release:

```bash
uv tool install https://github.com/professor3333/OrderWitness/releases/download/v0.9.0/orderwitness-0.9.0-py3-none-any.whl
ow --version
```

Or work from a clone, and replay the bundled example incident:

```bash
git clone https://github.com/professor3333/OrderWitness.git
cd OrderWitness
uv sync

# Build a guest image once. This step uses the network; replays never do.
docker build -f images/guest/Containerfile --build-arg LOCK=py312-pytest9.2.txt \
  -t orderwitness-guest:py312-pytest9.2 tests/guests

# Run the incident as one job: confirm it, find the polluter, then test what it changed.
uv run ow investigate --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --container orderwitness-guest:py312-pytest9.2 --ledger runs/ledger.db --candidate candidate.json

# Have the independent verifier replay the claim and sign its verdict, then check the signature.
uv run ow-verifier init        # once; ideally under the verifier's own OS account
uv run ow-verifier verify --candidate candidate.json \
  --project tests/fixtures/projects/env_polluter --out verdict.json
uv run ow check --verdict verdict.json --candidate candidate.json \
  --public-key ~/.config/orderwitness-verifier/verifier.pub
```

On the example, the job finds the polluter and claims `env:OW_FEATURE_FLAG` in 5 replays, with no model call, and the
verifier supports it with all 15 arm outcomes.

<details>
<summary><b>Step by step, up to a signed verdict and a bundle for the maintainer</b></summary>

```bash
# Confirm the incident: the victim passes alone, and the captured order fails.
uv run ow confirm --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --container orderwitness-guest:py312-pytest9.2

# Find the polluter in the captured order. In a ledger, the same search run again resumes
# and pays only for the replays it is missing.
uv run ow search --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --container orderwitness-guest:py312-pytest9.2 --ledger runs/ledger.db

uv run ow witness --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --polluter test_settings.py::test_enables_feature_flag \
  --container orderwitness-guest:py312-pytest9.2

# Explore a mechanism (unsigned): is the environment key OW_FEATURE_FLAG the reason?
uv run ow verify --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --polluter test_settings.py::test_enables_feature_flag \
  --handle env:OW_FEATURE_FLAG --container orderwitness-guest:py312-pytest9.2

# Get a signed verdict: freeze the claim, let the independent verifier replay it, check the signature.
uv run ow-verifier init        # once; ideally under the verifier's own OS account
uv run ow freeze --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --polluter test_settings.py::test_enables_feature_flag \
  --handle env:OW_FEATURE_FLAG --container orderwitness-guest:py312-pytest9.2 --out candidate.json
uv run ow-verifier verify --candidate candidate.json \
  --project tests/fixtures/projects/env_polluter --out verdict.json
uv run ow check --verdict verdict.json --candidate candidate.json \
  --public-key ~/.config/orderwitness-verifier/verifier.pub

# Package it for the maintainer, who can read report.md, replay it offline and record a decision.
uv run ow export --verdict verdict.json \
  --public-key ~/.config/orderwitness-verifier/verifier.pub --out env-polluter-bundle
uv run ow replay env-polluter-bundle/manifest.json --project tests/fixtures/projects/env_polluter \
  --public-key ~/.config/orderwitness-verifier/verifier.pub
uv run ow review env-polluter-bundle --decision accepted --reason "reproduced locally"
```

</details>

<details>
<summary><b>Command reference</b></summary>

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow doctor` | Checks this machine before it runs jobs: the engine answers and applies seccomp (running as root is a warning), and the guests' seccomp profile is the pinned one. With `--image`, a canary inside the image reports what a guest gets, against what the runner sets: user, capabilities, `no_new_privs`, seccomp, a refused `process_vm_readv`, read-only root and project, loopback only, no name resolution, the process and memory limits. With `--weights`, a model's file and the llama-server build must be the pin's ([ADR 0048](docs/decisions/0048-doctor.md)) | nothing failed | a check failed |
| `ow collect` | Lists node IDs in pytest's natural order without running them | collection complete | errors or no tests |
| `ow confirm` | Victim alone ×3, then the full captured order ×3 | incident confirmed | not confirmed |
| `ow search` | Narrows the captured order to a 1-minimal failing prefix, one replay per probe; `--strategy ranked` tests static suspects first; `--ledger` pays for each replay in the job ledger and resumes | polluter found | interaction, budget exhausted or not reproducible |
| `ow investigate` | Runs one incident as a ledger job: the references, a ranked search, one observing replay of the pair, then restores of what the polluter changed, chosen by the fixed policy or, when given, a pinned local model; `--replay` shows a finished job from its ledger with nothing run; `--delivery` runs a captured delivery against its commit's snapshot on the image `--profiles` approves for the repository, refusing a stored file that changed or an image the commit's dependencies no longer fit ([guide](docs/operations/github-app.md#8-run-the-delivery-as-a-job)) | a claim frozen for the verifier | closed without a claim |
| `ow cancel` | Records a request to cancel a ledger run: its job stops before the next replay or model call, freezes nothing and closes the run as cancelled. A run no worker holds is closed at once, with what it left open settled | the run is closed as cancelled | a worker still holds it, and will close it |
| `ow status` | Reads a job ledger without changing it, even while a job runs: every run's phase and spending, or one run's lease, spending against every limit, attempts, what is in flight and how it closed; `--events` adds its event log, and `--deliveries` lists the stored webhook deliveries with their answers and fetches, and `--checks` the approved checks and what was posted | the ledger was read | |
| `ow report` | Reports on a job ledger's last `--hours` (default 24) without changing it: its runs, leases and what is in flight as they stand, then the deliveries, runs, attempts and their charge, replays per image and decisions per pinned model with p50/p95 times, read from the receipts without their output; it ends with what needs attention ([guide](docs/operations/daily-report.md)) | nothing needs attention | a lease ended with attempts in flight, an attempt was lost, a receipt is missing or changed, failing replays rose, or a check has no answer |
| `ow compare` | Compares two arms on the same incidents from a table of outcomes ([ADR 0049](docs/decisions/0049-paired-analysis.md)): each arm's rate of supported mechanisms, the paired difference with a percentile bootstrap interval over repositories, the decision that interval and a declared margin give, the incidents where the arms disagree, the estimate without each repository, paired medians of replays and runner seconds, false claims on controls with their upper bound, and cost per supported mechanism, undefined when none is supported ([trial on development runs](results/paired-analysis/README.md)) | the comparison was made | |
| `ow backup` | Copies a job ledger, with SQLite's backup API so the copy is consistent while a job runs, and the receipts beside it into a new directory; every receipt and frozen claim the ledger committed must be there with its digest | a whole backup | |
| `ow restore` | Rebuilds a ledger from a backup at a new path, after checking every file against its manifest, then cancels each run that could still spend, so the copy never pays again for steps the original may have taken | every run settled | a run waits for a lease recorded in the backup |
| `ow capture` | Turns a project's own recorded CI run into an incident: the run's first failing test, every test that ran before it and the failure's signature, with the repository and commit given on the command line ([guide](docs/operations/recording-ci.md)) | an incident was written | no incident, and why |
| `ow pull` | Reads the GitHub App's own delivery log with its JWT and judges each delivery not yet stored as `ow serve` would, once its compactly re-serialized payload carries the logged signature, so nothing has to listen; `ow work --pull-secret-file` pulls at the start of each pass ([guide](docs/operations/github-app.md#or-pull-with-nothing-listening), [ADR 0042](docs/decisions/0042-pulling-deliveries.md)) |
| `ow fetch` | Fetches the stream each recorded delivery's run kept, as a GitHub App with Actions read: a token for that one repository, exactly one `orderwitness-events` artifact of the delivery's run, repository and commit, bounded and opened in memory, then captured as `ow capture` does; the outcome is recorded once ([guide](docs/operations/github-app.md#6-fetch-a-recorded-runs-stream)) | every recorded delivery fetched | GitHub could not be reached (exit 3), nothing recorded |
| `ow snapshot` | Downloads the source of each captured delivery's commit as the App, with a token limited to that repository and Contents read, and keeps it read-only beside the ledger under its tree digest, only if the archive is that commit, within bounds, and holds only files, directories and symlinks that stay in the tree ([guide](docs/operations/github-app.md#7-snapshot-the-commits-source)) | snapshotted, refused (tried again), or the archive's fault | GitHub unreachable (exit 3); a missing tree that no longer matches (exit 1) |
| `ow work` | Takes recorded deliveries through `ow fetch`, `ow snapshot` and `ow investigate --delivery` in one pass, or one pass every `--every` seconds: a delivery the profiles do not admit yet is reported once and kept; nothing is published and no model asked; one worker per ledger ([guide](docs/operations/github-app.md#steps-6-to-8-as-deliveries-arrive)) | pass done, or stopped | another worker holds the ledger (exit 2); GitHub or the engine failed during a single pass (exit 3) |
| `ow approve-check` | Prints the advisory check a signed bundle would post to the commit it describes, and records the owner's approval of exactly that check, by its digest, for 1 to 168 hours; only an accepted finding can be approved ([guide](docs/operations/github-app.md#9-publish-a-finding-as-a-check)) | approved | not approved, and why |
| `ow publish-check` | Posts an approved check once, as the project's GitHub App, completed and always neutral, with a token limited to the allowlisted repository and checks: write, and only while its commit is on a branch it was tested on; the ledger records it before GitHub is asked, and a lost answer is looked up before posting again | posted, found or already published | not published, and why; GitHub unreachable (exit 3) |
| `ow intake` | Judges one GitHub webhook delivery, given as its raw body and headers, as the listener will: the size and `X-Hub-Signature-256` before parsing, then the installation allowlist, the event, a failed run, a fork and the SHA; a signed answer is stored in the ledger before it is given, and the same delivery gets the same answer | recorded or ignored | refused |
| `ow serve` | Listens for GitHub webhook deliveries on a loopback address, one request at a time, and judges each as `ow intake` does; the response is the status code alone, and each answer is printed as one line ([guide](docs/operations/github-app.md)) | stopped with Ctrl-C | |
| `ow witness` | Victim alone ×3, then polluter → victim ×3 | order witness established | not established |
| `ow existing-tool` | Runs the pinned detect-test-pollution on the captured order, in the same container boundary, for the paired comparison | it named a polluter | it did not, or it was not run |
| `ow verify` | Five arms ×3: alone, pair, restore, sham, transfer. Unsigned, for exploration | mechanism supported | order witness only or inconclusive |
| `ow freeze` | Pins polluter, victim and handle to the source tree digest and the image ID | candidate written | |
| `ow-verifier verify` | Re-checks the tree, runs the five arms with its own seed, signs the verdict | mechanism supported | order witness only, inconclusive or stale |
| `ow check` | Checks a verdict's signature with the verifier's public key alone | authentic | rejected |
| `ow export` | Packages a signed verdict with its candidate, key, report and replay recipe | bundle written | |
| `ow replay` | Checks a bundle, then re-runs its five arms against the same source tree | verdict reproduced | different verdict, or not the verdict's source tree |
| `ow review` | Appends the owner's decision to the bundle's log, or shows the log | recorded | |
| `ow sweep` | Lists the labelled containers left by a run that was killed outright, old enough that no live run owns them; `--remove` removes them | none left | some listed, or a removal refused |
| `ow purge` | Lists the guest output kept beside a ledger's receipts once its replay settled at least `--days` ago (default 7), by the ledger's own record; `--remove` removes it, and the job still replays | none that old left | some listed, or a removal refused |
| `ow traces` | Summarizes a trace file that `--trace` wrote: each span's count, errors and p50/p95 durations, phase changes, and the decisions, tool calls and replays paid, repeated, refused or answered from the record ([guide](docs/operations/tracing.md)) | read | |

Every command exits `2` when input is rejected and `3` when the replay infrastructure fails. Add `--json report.json`
to keep the full per-trial report. `ow investigate` and `ow-verifier verify` take `--trace PATH`, which appends their
OpenTelemetry spans to a local file ([ADR 0038](docs/decisions/0038-traces.md)). `--unsandboxed-local --python PATH` runs replays on your machine instead, for
trusted projects only.

</details>

## Reading the verdicts

| Verdict | What it means |
|:--|:--|
| **Mechanism supported** | The polluter, run right before the victim, reproduced the target failure 3/3; restoring the named value before the victim rescued it 3/3; a sham restore did not 3/3; transferring only that value into a clean victim broke it the same way 3/3. Another value may also be sufficient. |
| **Order witness only** | The ordered pair reproduces the failure, but the named value did not pass every control. The pair is still a finding. The cause is left empty. |
| **Inconclusive** | The victim did not pass alone, or the order did not fail as recorded, so nothing is claimed. |
| **Stale** | The source tree changed since the claim was frozen. Nothing runs. |

A trial that times out, drifts from the requested order, hits a collection error, or skips the victim is `invalid`,
with a typed reason, and never counts as evidence. A model's opinion never counts either: only the verifier issues a
verdict. A finding supports triage. It is not a guarantee about the fix, and OrderWitness never edits source.

## How it works

A claim is only as strong as the experiment behind it. OrderWitness climbs a ladder of controlled replays, and every
rung must hold in **every** fresh trial:

```mermaid
flowchart LR
    I["Incident<br/>captured order · victim<br/>target signature"]
    C["ow confirm<br/>victim alone ×3<br/>captured order ×3"]
    S["ow search<br/>order-preserving narrowing<br/>≤ 24 replays"]
    W["ow witness<br/>victim alone ×3<br/>polluter → victim ×3"]
    OW(["Order witness"])
    F["ow freeze<br/>claim pinned to<br/>source tree + image"]
    V["ow-verifier<br/>its own seed · five arms ×3<br/>signs the verdict"]
    MS(["Mechanism supported<br/>signed"])
    OO(["Order witness only<br/>cause left empty"])
    I --> C --> S --> W --> OW
    OW --> F --> V
    V -- every arm holds --> MS
    V -- any arm fails --> OO
    classDef done stroke:#2da44e,stroke-width:3px
    classDef partial stroke:#bf8700,stroke-width:2px
    class OW,MS done
    class OO partial
```

1. **Confirm the incident.** The victim must pass alone, and the full captured order must fail with the incident's
   *target signature*: phase, exception type and the innermost failing line inside the project.
2. **Find the polluter.** Order-preserving delta debugging narrows the captured order until removing any single
   remaining test stops the failure. Ranked search first tests the predecessors that a static reading says write
   shared state, as recorded hypotheses.
3. **Witness the pair.** The polluter, run right before the victim, must reproduce that exact failure in every trial,
   while the victim keeps passing alone.
4. **Name the mechanism.** Restore, sham and transfer, as above. Captured values never leave memory: reports record
   only whether a state changed.
5. **Have it accepted by someone else.** `ow freeze` pins the claim to the project's tree digest and the image's
   content-addressed ID. `ow-verifier` re-checks the tree, draws its own seed, runs all five arms and signs the
   verdict. Anyone can check it with the public key alone, using `ow check`.

`ow investigate` runs steps 1 to 4 as one **job**. Every replay is paid for in a SQLite ledger that reserves its worst
case first, so a crashed job resumes instead of paying twice, and `ow cancel` stops one before its next paid step.
`ow backup` and `ow restore` copy a ledger with its receipts, and a restored copy never pays twice either. What a
guest printed is kept beside its receipt, outside what the ledger commits, and `ow purge` removes it after a week. The
fixed policy decides each step. A pinned local model is asked only when the polluter changed several values. Neither can
accept its own claim.

<p align="center">
  <img alt="Terminal output of ow verify on parse_it: all five arms hold for env:TEST_ENV. The victim passes alone, fails after the polluter, passes when TEST_ENV is restored, still fails after a sham restore, and fails when only a donor's TEST_ENV is transferred; mechanism supported" src="docs/assets/verify-parse-it.svg" width="100%">
</p>

The [architecture page](docs/architecture.md) covers the processes, trust boundaries and every component. The case
studies walk through [parse_it](docs/case-studies/parse_it.md) and
[identixone-python](docs/case-studies/identixone-python.md) step by step. [ljson](docs/case-studies/ljson.md) shows a
mechanism the verifier rejected each time it was claimed, and [wcraas_common](docs/case-studies/wcraas_common.md) a
partial verdict: a value that causes the failure, but not alone.

## Isolation, tested from inside

Replays execute other people's test code, so every trial gets a fresh, locked-down container. Each boundary is
verified **from inside the guest** by a probe that tries to break it ([all 19 probes](docs/architecture.md#isolation-verified-from-inside-the-guest)):

| Boundary | Enforced by | Probe inside the guest |
|:--|:--|:--|
| Network | `--network=none` | TCP connect and DNS lookup fail |
| Source | read-only bind mount; an incident may ask for a writable scratch copy in `/tmp` | writing to the project fails |
| Filesystem | `--read-only` root, 512 MiB `/tmp` tmpfs | writing to `/usr/local` fails; `/tmp` works |
| Host disk | read-only output directory holding only the files the recorder writes; `--ulimit fsize` at the scratch size | a new file in `/ow/out` is refused; the file size limit is 512 MiB |
| Privileges | uid 10001, `--cap-drop=ALL`, `no-new-privileges`, the engine's default seccomp profile less 14 syscalls ([ADR 0046](docs/decisions/0046-guest-seccomp-profile.md)) | no capabilities, `NoNewPrivs: 1`, `Seccomp: 2`; reading process memory with `process_vm_readv` is refused |
| Resources | 2 CPUs · 1.5 GiB without swap · 128 processes | cgroup `cpu.max`, `memory.max`, `memory.swap.max`, `pids.max` |
| Host data | explicit environment only, no extra mounts | host canary variable absent; symlinks to a host file unreadable; engine socket absent |
| Cleanup | killed by name on timeout and removed by the run; what a run killed outright leaves is found by `ow sweep` | no container outlives a run that ends normally, timed out or not |

> [!WARNING]
> The trust model is **reviewed repositories**, not untrusted pull requests. A container shares its host's kernel.
> [ADR 0002](docs/decisions/0002-container-isolation-for-replays.md) lists the known gaps, such as a rootful engine
> and no VM per job. The [threat model](docs/threat-model.md) names the control and the test behind each threat, prompt
> injection included.

**What is in each image.** Every recipe image has a CycloneDX inventory beside its recipe, read from inside the image
under the same boundary: its Python distributions and Debian packages. A test keeps each tied to its recipe's base,
lock and Containerfile. The first scan of all 86 against OSV found advisories in every image, in locked packages and
in the base images' own `pip`, `setuptools` and `wheel`. They inform an image's approval and do not block it: the
images reproduce historical snapshots, and the boundary above is what protects the host
([ADR 0045](docs/decisions/0045-guest-image-inventory-and-scan.md), [scan](results/image-scan/README.md)).

**A hostile project, run end to end.** A synthetic project whose source and output give orders to an agent, with a
file named like a secret, a link out of the project and state values built at run time, runs through a real job in
containers with a model scripted to obey every instruction it sees. Every forbidden request is refused before
anything runs, nothing a test printed or built at run time reaches a prompt, and the verifier refuses the decoy key
the project asks for and supports the real one ([ADR 0041](docs/decisions/0041-hostile-fixtures.md),
`tests/security/`).

**Every terminal outcome, end to end.** On our own fixture projects, in containers, every CI run takes:
- a recorded red run through capture, a job with no model call, the verifier, a check, an exported bundle and its
  replay, to a signed `mechanism_supported`;
- a claim whose transfer fails to a signed `order_witness_only` that replays;
- a failed prediction that changes the next probe;
- two incidents that do not reproduce to `inconclusive`;
- a stream from parallel workers to no incident at all
  (`tests/integration/container/test_outcomes_end_to_end.py`).

## Project status

- [x] In-guest recorder: actual order, phases and normalized failure signatures, from Python 3.6 to 3.12 and pytest
  3.5 to 9
- [x] Locked-down container runner, with every boundary probed from inside the guest
- [x] Polluter search: order-preserving delta debugging, and opt-in ranked search from a static reading
- [x] Five-arm mechanism verification, for environment variables and module attributes holding plain data
- [x] Independent signing verifier, and offline-replayable evidence bundles with a review log
- [x] Pre-registered screening of the iPFlakies dataset: 154 repositories screened, 71 reproduced, every outcome
  recorded
- [x] Job ledger: worst-case reservations, fenced leases, crash recovery that never pays twice, and cancellation
- [x] Typed tool actions, a provider contract, and two pinned local models (Qwen2.5-Coder 1.5B and 7B) behind a
  grammar
- [x] Job loop (`ow investigate`): references, search, observed attributes and restores, with claims only on the job's
  own receipts
- [x] Clean-machine reproduction of every published bundle on GitHub-hosted runners, 14 published runs, and weekly
- [x] Versioned releases with a manifest and an evidence archive, a changelog and a citation file
- [x] An [evidence explorer](https://professor3333.github.io/OrderWitness/) that lists every published record, with
  each verdict's signature checked when it is built
- [x] Held-out run of job policy 4 on five fresh incidents
  ([#71](https://github.com/professor3333/OrderWitness/issues/71)): two mechanisms verified
- [x] The 7B model in the job loop ([#75](https://github.com/professor3333/OrderWitness/issues/75)): as good as the
  fixed policy on the incidents it was asked about, and no better
- [x] Job policy 5: no replay times in a model's prompt, and only the polluter's own handles on offer
  ([results](results/job-loop-policy5/README.md))
- [x] Job policy 6: a mechanism claim on offer only after a rescue. This is the version frozen for the paired
  comparison ([results](results/job-loop-policy6/README.md))
- [x] The plain search the comparison needs: the same 11 mechanisms as the fixed policy on 37 development incidents, with
  326 replays against 283 ([results](results/job-loop-plain/README.md))
- [x] The comparison's other arms: two model arms, a one-shot answer and a general agent, whose prompts are not frozen
  yet ([#127](https://github.com/professor3333/OrderWitness/issues/127)), and an existing tool, detect-test-pollution.
  On the 25 development incidents it could run on, it named the fixed policy's polluter every time
  ([results](results/existing-tool-dev/README.md))
- [x] A [locked evaluation set](benchmark/locked/README.md): 24 incidents no policy has seen, and 12 negative controls
- [ ] The paired comparison on that set, against deterministic baselines and an existing tool (milestone 5,
  [#122](https://github.com/professor3333/OrderWitness/issues/122)). flakehound needs Python 3.10 or newer, and every
  incident in the set runs on 3.6 to 3.8, so it cannot be that tool
- [x] A code index for `locate` and `read`: the index and both tools exist
  ([ADR 0029](docs/decisions/0029-code-index.md)), and found the writer for 5 of 11 verified handles against 3 for a
  text search ([results](results/code-index/README.md)). Policy 7 offers them to a model choosing restores
  (`ow investigate --reads-code`, [ADR 0030](docs/decisions/0030-a-model-that-reads-code.md)). With the 1.5B it did not
  help: no verified mechanism, as without the tools ([results](results/job-loop-policy7/README.md)). The 7B is still to
  be measured
- [ ] The verifier under its own OS account ([#74](https://github.com/professor3333/OrderWitness/issues/74)), and
  VM-level isolation
- [x] Backup and restore of a job ledger and its receipts ([ADR 0028](docs/decisions/0028-ledger-backup-and-restore.md))
- [x] GitHub check and webhook intake (milestone 6): deliveries are verified, allowlisted and stored with their answer
  (`ow intake`, [ADR 0031](docs/decisions/0031-webhook-intake.md)) and received by a loopback listener (`ow serve`,
  [ADR 0032](docs/decisions/0032-webhook-listener.md)). A project's own recorded CI run becomes an incident with
  `ow capture` ([ADR 0033](docs/decisions/0033-captured-incidents.md)), and `ow fetch` downloads a recorded
  delivery's stream as a GitHub App and captures it ([ADR 0034](docs/decisions/0034-fetching-a-recorded-stream.md)).
  An accepted finding is posted to its commit as an advisory, neutral check, once and only with the owner's approval
  (`ow approve-check`, `ow publish-check`, [ADR 0035](docs/decisions/0035-advisory-check.md)). `ow snapshot` keeps
  the source of each captured commit, read-only under its tree digest
  ([ADR 0036](docs/decisions/0036-commit-snapshots.md)), and `ow investigate --delivery` runs the delivery as a job
  on the image the owner approved for the repository, refusing one the commit's dependencies no longer fit
  ([ADR 0037](docs/decisions/0037-jobs-from-deliveries.md)). A container test runs that whole path, from a recorded
  red run to a mechanism claim, against GitHub stand-ins. `--trace` writes a job's and a verification's
  OpenTelemetry spans to a local file, holding identifiers, digests, codes and timings but nothing of the project
  ([ADR 0038](docs/decisions/0038-traces.md)). A rollback to the previous release was rehearsed and timed
  ([ADR 0039](docs/decisions/0039-rolling-back-a-release.md)). `ow work` runs fetch, snapshot and each admitted
  delivery's job as deliveries arrive, one worker per ledger ([ADR 0040](docs/decisions/0040-delivery-worker.md)).
  The whole path was shown on a repository the owner controls: a failed CI run became a verified mechanism and a
  neutral check on its commit ([results](results/github-app-demonstration/README.md)). `ow pull` takes deliveries from
  the App's own delivery log instead, so nothing has to listen: a red run on the same repository reached a mechanism
  claim in one `ow work --pull-secret-file` pass of 20 s, with the webhook pointing at an address that never answers
  ([ADR 0042](docs/decisions/0042-pulling-deliveries.md), [results](results/pull-intake/README.md)). A check is posted
  only while its commit is on a branch it was tested on: after a real force-push dropped an approved finding's commit,
  nothing was posted, and the same approval posted the check once the commit was back
  ([ADR 0043](docs/decisions/0043-checks-follow-their-branch.md), [results](results/force-push/README.md)).

> [!WARNING]
> **The models do not add value yet.** The fixed policy finds every mechanism the verifier has supported, with no model
> call. Of 32 development incidents, 8 leave a model something to choose. There the 7B claimed the same three verified
> mechanisms as the fixed policy, with more replays and about 21 minutes of inference, and the 1.5B claimed none of
> them. Until a paired comparison on a locked set shows otherwise, the fixed policy stays the default
> ([results](results/job-loop-models/README.md), [model card](docs/model_card.md)).

<details>
<summary><b>Milestones</b></summary>

| | Milestone | Goal | Status |
|:--:|:--|:--|:--|
| ✅ | **0 · Validate** | Reproduce real pairs in full-repository environments | reproduction gate met on two repositories, both with a supported mechanism; maintainer interviews not done |
| 🚧 | **1 · Vertical slice** | Record, replay and verify one environment-variable mechanism end to end | mechanisms signed on eight repositories, six from the pre-registered sample; the job loop runs incidents end to end; a dedicated OS account for the verifier remains |
| ✅ | **2 · Runtime and retrieval** | Durable job ledger, budgets, crash recovery, code index | ledger, typed tool actions, provider contract and metered handlers done (ADRs 0012–0014); code index and its two tools built and measured on development incidents (ADR 0029), and offered to a model by the opt-in policy 7, measured with the 1.5B: no verified mechanism (ADR 0030) |
| 🚧 | **3 · Diagnostic intelligence** | Ranked search baseline, hypothesis-driven probes | ranked search with recorded hypotheses; attribute handles (ADR 0011); jobs observe changed attributes and reached all four signed attribute mechanisms on their own, plus a fifth (ADR 0020, development cases) |
| 🚧 | **4 · Reliability and security** | Isolation, offline execution, redaction, signed manifests | container isolation and signed verdicts done; a hostile project run end to end, every forbidden request refused (ADR 0041); bounded guest writes; every recipe image inventoried and scanned (ADR 0045); a seccomp profile narrowed from the engine default (ADR 0046) |
| 🚧 | **5 · Controlled evaluation** | Paired comparison against strong deterministic baselines | declared held-out runs of the fixed policy; the evaluation set is locked (ADR 0023); the paired comparison's analysis is built and tried on development runs (ADR 0049); the comparison itself is not started |
| ✅ | **6 · Production integration** | GitHub check, webhook intake, backup and restore | ledger backup and restore (ADR 0028) and `ow status` done; webhook deliveries received, verified and stored (ADRs 0031, 0032); incidents captured from a project's own CI run (ADR 0033) and fetched for a recorded delivery (ADR 0034); approved findings posted as advisory checks (ADR 0035); captured commits snapshotted (ADR 0036) and run as jobs on an approved image (ADR 0037); jobs and verifications traced (ADR 0038); a rollback to 0.5.0 rehearsed (ADR 0039); a worker taking deliveries to their jobs (ADR 0040); demonstrated end to end on an owned repository ([results](results/github-app-demonstration/README.md)) |
| 🚧 | **7 · Release** | Clean-machine reproduction, documentation, demo | clean-machine reproduction of every bundle; versioned releases from v0.1.0 (ADR 0018); demo not done |

</details>

## Development

How to propose a change, and the rules results follow, are in [CONTRIBUTING.md](CONTRIBUTING.md).

```bash
uv sync                 # create the environment from uv.lock
uv run pytest           # full suite; container tests skip when no engine is running
uv run ruff check       # lint
uv run ruff format      # format
uv run mypy             # strict type-check

# Run the fixture projects under another guest interpreter:
OW_GUEST_PYTHON=/path/to/python3.8 uv run pytest tests/integration -m "not container"
```

CI runs lint, strict type-checking and the full suite on every push and pull request, including the container
boundary probes, which can never silently skip there. The integration suites run again under Python 3.8 guests with
pytest 6.2 and 4.6. Tests need no API keys and no model weights, and CI never downloads upstream projects.

<details>
<summary><b>Reproducing the published evidence</b></summary>

`make reproduce` downloads and verifies every upstream source, rebuilds the guest images and replays every published
bundle with the published verifier key pinned. It exits 0 only if every signed verdict is reproduced. The
`reproduce` workflow runs the same command on a fresh GitHub-hosted runner every Monday, and whenever it is started by
hand ([ADR 0010](docs/decisions/0010-hosted-reproduction-runner.md)). Guides:
[reproducing on a second machine](docs/operations/second-machine.md) and
[running the verifier under its own account](docs/operations/verifier-account.md) and
[receiving webhook deliveries from a GitHub App](docs/operations/github-app.md) and
[recording a project's CI run](docs/operations/recording-ci.md) and [tracing a job](docs/operations/tracing.md) and
[rolling back a release](docs/operations/rollback.md).

</details>

<details>
<summary><b>Checking a local model</b></summary>

The model is not part of the repository. Download the pinned file from its source revision, check its SHA-256, and
run the smoke check, which needs llama.cpp's `llama-server` (build b11960) on the `PATH`:

```bash
curl -fL -o qwen2.5-coder-1.5b-instruct-q4_k_m.gguf \
  https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/f86cb2c1fa58255f8052cc32aeede1b7482d4361/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf
uv run ow model-smoke --weights qwen2.5-coder-1.5b-instruct-q4_k_m.gguf --json smoke.json
```

Weights that are not the pinned file exit 2 before anything starts; a server that is not the pinned build exits 3.

</details>

<details>
<summary><b>Releases</b></summary>

Every [release](https://github.com/professor3333/OrderWitness/releases) is a tag `vMAJOR.MINOR.PATCH` on `main`.
Its notes come from the [changelog](CHANGELOG.md). Each release carries:
- the wheel and source distribution;
- a release manifest (the commit, the job policy and prompt digests, the verifier key id);
- an archive of every signed verdict and evidence bundle;
- `SHA256SUMS`.

A 0.x version says the interface can still change; `v1.0.0` waits for the blueprint's release gates
([ADR 0018](docs/decisions/0018-versions-and-releases.md)). The notes end with the pull requests merged since the
previous release.

To make a release:
1. Add each change to the changelog's Unreleased section as it lands.
2. In one pull request, move Unreleased under the new version and date, and bump the version in `pyproject.toml`,
   `uv.lock`, `CITATION.cff` and the install command in the quick start. Unit tests fail until all of them agree.
3. After that pull request is merged, dry-run the `release` workflow on `main`, then push an annotated tag.

The tag starts the workflow:
- it checks the tag against the version and the changelog;
- it runs every check, then builds the package and installs it in a clean environment;
- the installed CLI runs the demo job and re-checks every signed verdict;
- finally, it publishes the release.

A bad release is never moved or deleted. Roll back by installing the previous release's wheel from its assets,
checked against its `SHA256SUMS`, then fix forward with a new release. Ledgers only move forward: an older release
refuses a newer ledger schema without writing to it, so keep that ledger aside, start a new one, and reopen it after
rolling forward ([guide](docs/operations/rollback.md), [ADR 0039](docs/decisions/0039-rolling-back-a-release.md)).
The rehearsal from `b079779` back to 0.5.0 went back in under 3 seconds and still replayed three signed bundles
([record](results/rollback/README.md)).

</details>

<details>
<summary><b>Screening new repositories</b></summary>

Curators bring up new benchmark incidents with `ow-curate`, following the pre-registered protocol in
[ADR 0008](docs/decisions/0008-pre-registered-screening.md):

```bash
uv run ow-curate sample --seed 20261206 --out sample.json   # verified CSV, seeded order
uv run ow-curate survey workspaces/<project>                 # recipe facts, read as data
uv run ow-curate draft --project workspaces/<project> --container <image> ... --out incident.json
uv run ow confirm --project workspaces/<project> --incident incident.json --container <image>
uv run ow-curate control --kind fails_alone --project workspaces/<project> --container <image> ... --out control.json
uv run ow-curate record --sample sample.json --ledger records.jsonl --position N --status ...
uv run ow-curate summary --sample sample.json --ledger records.jsonl
uv run ow-curate inventory --jobs 3                          # each recipe image's inventory, read from inside
uv run ow-curate scan --out results/image-scan/<date>/report.json   # ask OSV about every inventoried package
```

</details>

<details>
<summary><b>Design decisions</b></summary>

| ADR | Decision |
|:--|:--|
| [0001](docs/decisions/0001-dependency-free-in-guest-recorder.md) | The in-guest recorder is a dependency-free pytest plugin that runs under old project interpreters |
| [0002](docs/decisions/0002-container-isolation-for-replays.md) | Replays run in locked-down disposable containers, with the boundary verified from inside, and the known gaps recorded |
| [0003](docs/decisions/0003-five-arm-mechanism-verification.md) | A mechanism verdict rests on five controlled arms: alone, pair, restore, sham and transfer |
| [0004](docs/decisions/0004-order-preserving-polluter-search.md) | Polluter search is order-preserving delta debugging with a replay budget |
| [0005](docs/decisions/0005-independent-signing-verifier.md) | An independent verifier, with its own key, replays every claim and signs the verdict |
| [0006](docs/decisions/0006-evidence-bundles.md) | Evidence bundles derive everything from the signed verdict and replay offline |
| [0007](docs/decisions/0007-ranked-polluter-search.md) | Ranked search tests static suspects first, and stays opt-in until evaluated |
| [0008](docs/decisions/0008-pre-registered-screening.md) | Dataset candidates are screened in a pre-registered order, and every outcome is recorded |
| [0009](docs/decisions/0009-scratch-copy-workspace.md) | Tests can run in a writable scratch copy while the source stays read-only |
| [0010](docs/decisions/0010-hosted-reproduction-runner.md) | A GitHub-hosted runner reproduces the published evidence, by hand and weekly |
| [0011](docs/decisions/0011-module-attribute-handles.md) | Module-attribute state handles with JSON values, restored in place |
| [0012](docs/decisions/0012-job-ledger.md) | A SQLite job ledger with worst-case reservations and fenced leases |
| [0013](docs/decisions/0013-typed-tool-actions.md) | Typed tool actions, issued handles and a registry that refuses before dispatch |
| [0014](docs/decisions/0014-provider-boundary.md) | One provider contract, and every model call paid for through the ledger |
| [0015](docs/decisions/0015-local-inference.md) | A pinned local model, served on a private socket, held to a grammar per job |
| [0016](docs/decisions/0016-job-loop.md) | One job, one ledger run: references, a fixed fast path, then one paid decision at a time |
| [0017](docs/decisions/0017-searching-policy.md) | The fixed policy searches for the polluter first; a model only chooses which written key to restore |
| [0018](docs/decisions/0018-versions-and-releases.md) | Semantic versions, tags on main, releases published from a tag by a checked workflow |
| [0019](docs/decisions/0019-restore-order.md) | Job policy 3: restore the keys the victim names or shares words with first; refuse PASS and PWD names |
| [0020](docs/decisions/0020-observed-attribute-handles.md) | Observe which project attributes the polluter changed, by name only, and issue them to jobs as policy 4 |
| [0021](docs/decisions/0021-evidence-explorer.md) | A static evidence explorer on GitHub Pages, built from the committed results, with every signature checked |
| [0022](docs/decisions/0022-what-a-job-shows-its-model.md) | Job policy 5: show a model no replay times, and offer it only the handles its polluter writes |
| [0023](docs/decisions/0023-locked-evaluation-set.md) | The locked evaluation set: 24 unread incidents and 12 negative controls, chosen by a rule written before any control is run |
| [0024](docs/decisions/0024-claim-only-what-was-rescued.md) | Job policy 6: offer a model a mechanism claim only for a handle whose restore rescued the victim |
| [0025](docs/decisions/0025-comparison-arms.md) | The arms of the paired comparison: what each one gets, and what it may use |
| [0027](docs/decisions/0027-cancelling-a-job.md) | Cancel a job by a request in the ledger: its next step is refused, and its run closes as cancelled |
| [0028](docs/decisions/0028-ledger-backup-and-restore.md) | Back up a ledger with SQLite's backup API and its receipts; a restore cancels every run that could still spend |
| [0029](docs/decisions/0029-code-index.md) | Index a tree's Python definitions and their literal facts with `ast`, for `locate` and `read` |
| [0030](docs/decisions/0030-a-model-that-reads-code.md) | Job policy 7, opt-in: a model choosing restores may also locate and read the tree's code |
| [0031](docs/decisions/0031-webhook-intake.md) | Webhook intake: check size and signature before parsing, then store every signed delivery with its answer |
| [0032](docs/decisions/0032-webhook-listener.md) | The webhook listener binds a loopback address only and serves one bounded request at a time |
| [0033](docs/decisions/0033-captured-incidents.md) | A recorded CI run gives at most one incident: its first failure, with every test before it, and nothing relaxed to keep one |
| [0034](docs/decisions/0034-fetching-a-recorded-stream.md) | Fetch a recorded run's stream with a token for one repository and Actions read, checked against the delivery, bounded, and never followed with credentials |
| [0035](docs/decisions/0035-advisory-check.md) | A check is always neutral, rendered from a signed bundle, approved by its digest for at most 7 days, and posted once |
| [0036](docs/decisions/0036-commit-snapshots.md) | A captured commit's source comes from its archive, checked to be that commit, bounded, unpacked with every entry checked first, and kept read-only under its tree digest |
| [0037](docs/decisions/0037-jobs-from-deliveries.md) | A captured delivery runs as a job against its commit's snapshot on the image the owner approved for its repository by content ID, refused if the commit changed a dependency file the image was built from |
| [0038](docs/decisions/0038-traces.md) | `--trace` writes a job's and a verification's OpenTelemetry spans as OTLP JSON lines to a local file, through the command's own tracer provider, with allowlisted attributes holding identifiers, digests, codes and timings only, and exceptions kept by type alone |
| [0039](docs/decisions/0039-rolling-back-a-release.md) | A rollback reinstalls the previous release from its checked assets; ledgers only move forward, so an older release refuses a newer schema without writing and the newer ledger is kept for rolling forward; the rehearsal against 0.5.0 is declared, timed and published |
| [0040](docs/decisions/0040-delivery-worker.md) | `ow work` takes recorded deliveries through fetch, snapshot and their fixed-policy job in one pass, or one pass every N seconds, through the commands' own code; one worker per ledger, never publishing or asking a model |
| [0041](docs/decisions/0041-hostile-fixtures.md) | A synthetic hostile project runs end to end in `tests/security`: a scripted model obeys its injected instructions, every forbidden request is refused, no canary reaches anything shown or published, and the verifier refuses the decoy |
| [0042](docs/decisions/0042-pulling-deliveries.md) | `ow pull` reads the App's own delivery log with its JWT and gives each new delivery to the listener's intake function, once its compactly re-serialized payload matches the logged signature; `ow work --pull-secret-file` pulls each pass, so nothing listens on the network |
| [0043](docs/decisions/0043-checks-follow-their-branch.md) | A check is posted only while GitHub shows its commit on a branch it was tested on (its recorded runs' branches, or one the owner names), so a force-push that dropped the commit stops it; a deleted branch counts only through the default branch |
| [0044](docs/decisions/0044-guest-output-expires.md) | What a guest printed is kept beside its receipt, outside the digest the ledger commits, so `ow purge` can remove it once its replay settled a week ago (by the ledger's clock) and the job still replays; backups leave it out |
| [0045](docs/decisions/0045-guest-image-inventory-and-scan.md) | Every recipe image has a CycloneDX inventory read from inside it, tied to its recipe's pins; a dated OSV scan informs an image's approval and never blocks it |
| [0046](docs/decisions/0046-guest-seccomp-profile.md) | Guests run under the engine's default seccomp profile less fourteen syscalls (process inspection, native AIO and four others), derived in code from the pinned upstream file |
| [0047](docs/decisions/0047-operating-report.md) | `ow report` reads a job ledger and its receipts without changing them and says what needs attention: a lost attempt, a missing or changed receipt, a lease that ended with work in flight, a rise in failing replays, a check with no answer |
| [0048](docs/decisions/0048-doctor.md) | `ow doctor` checks the engine, the shipped seccomp profile, a pinned model and, from inside an image, the replay boundary a guest gets, before a machine runs jobs |
| [0049](docs/decisions/0049-paired-analysis.md) | The paired comparison's analysis is code fixed before the locked run: incidents as units with seeds averaged, a seeded bootstrap over repositories, a decision from the interval and a declared margin, and cost per success undefined at zero |
</details>

## Limitations

- **Serial pytest only.** Parallel-worker races and external services are out of scope.
- **One polluter per finding.** Failures that need several earlier tests together are reported as interactions,
  without a cause.
- **State handles are environment variables and module attributes holding plain JSON data.** Loggers, caches,
  `sys.modules`, closures and C-extension state stay out of reach. A binding in a module that the polluter's run never
  imports cannot pass the transfer arm.
- **A supported handle may not be the only sufficient one,** and a 1-minimal search result is not necessarily the
  shortest.
- **Instrumentation can alter a failure.** Every observing and restoring arm is checked against the plain pair, but
  that is a check, not a proof.
- **Small samples.** 0 of 8 accepted controls still allows a false-acceptance rate up to 31% at 95% confidence.
- **Contamination is high.** Every incident is a public iPFlakies pair, and a model's training data is unknown.
- **The trust model is reviewed repositories.** It is not safe for untrusted pull requests, and a container shares
  the host kernel.
- **Old projects may not build.** 14 of the 154 screened repositories declare only Python 3.5 or older.

## Data and attribution

Order-dependent pairs come from the iPFlakies dataset by Wang, Chen and Lam
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)), licensed CC BY 4.0. Third-party project source
is never redistributed: recipes and incidents hold identifiers, digests and dependency locks only. Each recipe's
`source.json` names the upstream license at its revision, and [ATTRIBUTION.md](ATTRIBUTION.md) lists every project
with its revision and license, the dataset notice and the model's license; a test keeps it in step with the recipes.
The [dataset card](docs/dataset_card.md) describes how the incidents were sampled, screened and made, and their known
biases.

To cite OrderWitness or its published results, use [CITATION.cff](CITATION.cff), which GitHub also offers as "Cite
this repository".

## Contributing and security

Issues are the way in: report a bug, a wrong verdict, or an idea, and the changelog credits the issue that leads to a
change ([CONTRIBUTING.md](CONTRIBUTING.md)). Report vulnerabilities privately, as [SECURITY.md](SECURITY.md) describes.

## License

[Apache-2.0](LICENSE)
