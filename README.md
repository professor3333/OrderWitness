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

**[Quick start](#quick-start)** · **[Results](#results-at-a-glance)** · **[How it works](#how-it-works)** · **[Evidence explorer](https://professor3333.github.io/OrderWitness/)** · **[Documentation](#documentation)** · **[Status](#project-status)**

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

## The experiment behind every claim

Every claim about a value is a controlled experiment: five arms, each run three times, every time in a fresh
container. The verdict comes from the separate verifier, never from the tool that made the claim.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/arms-dark.svg">
  <img alt="The five arms of a mechanism check, three fresh runs each, shown for parse_it's claim env:TEST_ENV. Alone: the victim passes. Pair: after the polluter it fails as in CI. Restore: with TEST_ENV put back first it passes. Sham: with a placebo key restored it still fails. Transfer: with only TEST_ENV set from a donor run it fails the same way. All 15 agreeing gives mechanism supported, signed by the independent verifier; otherwise order witness only, and the cause stays empty." src="docs/assets/arms-light.svg" width="100%">
</picture>

A rescue by the sham would mean the hook did the work, not the value. A transfer that fails means the value is not
enough on its own. Either way, only the ordered pair is reported
([ADR 0003](docs/decisions/0003-five-arm-mechanism-verification.md)).

## Results at a glance

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/numbers-dark.svg">
  <img alt="Headline numbers, read from the committed records: 71 of 154 recorded pairs reproduce in their full repositories; 14 repositories with a mechanism the verifier signed; 0 of 9 near-miss controls accepted as a cause; 18 of 18 bundles reproduced on a clean GitHub runner; 19 of 19 container boundaries hold, probed from inside." src="docs/assets/numbers-light.svg" width="100%">
</picture>

Order-dependent pairs recorded by the [iPFlakies](https://doi.org/10.5281/zenodo.6176417) dataset, replayed in their
**full repositories** on each project's own interpreter, inside isolated containers:

| What | Measured |
|:--|:--|
| Recorded pairs that reproduce as real incidents, in a [pre-registered screening order](results/screening/) | **71 of 154** repositories |
| Repositories with a mechanism the independent verifier signed | **14** repositories ([evidence explorer](https://professor3333.github.io/OrderWitness/)) |
| Polluter found by the job loop's search, with no model call | **32 of 32** development incidents ([policy 4](results/job-loop-policy4/README.md)) |
| Failures explained by a verified mechanism, job loop | **9 of 32** development incidents (policy 4); held out and declared before the run, **2 of 5** ([policy 4](results/job-loop-policy4-heldout/README.md)) and **1 of 19** (policy 3) |
| Near-miss controls accepted as mechanisms | **0 of 9** ([signed](results/signed/README.md)) |
| Job claims the verifier refused | **1 of 12** in policy 4's two runs (ljson: the transfer could not be tested) |
| Published bundles reproduced on a fresh GitHub-hosted runner | **18 of 18**, in the 21st published clean-machine run, at the 0.15.0 release ([record](results/reproduction/2026-12-29-github-hosted-2.json)) |
| Container boundaries that hold, probed from inside the guest | **19 of 19**; 16 of them fail without isolation (negative control) |
| What a pinned local model added over the fixed policy | **nothing yet**: on the 8 incidents that reach a model, the 7B claimed the same **3 of 3** verified mechanisms, and the 1.5B **0 of 3** ([results](results/job-loop-models/README.md)) |

<sub>[ACTUAL RESULT, 2026-12-01 to 2026-12-23.] The tiles are drawn from the committed records by
[`docs/assets/render_figures.py`](docs/assets/render_figures.py), and a test keeps them equal to the records. All
incidents are public, so contamination is graded HIGH. "Development" incidents were seen while the policy was built.
The [evaluation page](docs/evaluation.md) sets every acceptance gate from the design against these numbers and lists
what is not measured yet: above all, the paired comparison against strong deterministic baselines. Every record
behind them is listed in the [evidence explorer](https://professor3333.github.io/OrderWitness/).</sub>

<details>
<summary><b>Nine signed mechanisms, each beside a near-miss control</b></summary>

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
| [`Erik-White/ColonyScanalyser`](results/bundles/ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count/report.md) @ `38034b7` | a counter on a class, in a `src/` project | the per-instance number the victim's assertion reads |

The [verdicts and public key](results/signed/) are published, and each verdict ships as an
[evidence bundle](results/bundles/) with a reviewer's report. The test suite checks every verdict and bundle on each
commit. Three more repositories, chuda, engfmt and policyuniverse, have mechanisms the verifier signed for claims the
job loop made on its own; the [evidence explorer](https://professor3333.github.io/OrderWitness/) lists every verdict.

</details>

## Quick start

**Requirements:** [uv](https://docs.astral.sh/uv/), Python 3.12, and a Docker-compatible container engine (Docker
Engine, Docker Desktop or OrbStack).

Install the CLI from a release:

```bash
uv tool install https://github.com/professor3333/OrderWitness/releases/download/v0.16.0/orderwitness-0.16.0-py3-none-any.whl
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

Every command, with what it does and what its exit status means, is in the
[command reference](docs/commands.md).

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

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/pipeline-dark.svg">
  <img src="docs/assets/pipeline-light.svg" width="100%" alt="The five steps from a red CI run to a signed verdict: confirm the incident, search for the polluter, witness the pair, explain it by restoring one value at a time, and have the separate verifier run the five arms and sign. The first four steps are one ledger job, ow investigate. A job ends inconclusive, as an order witness, or as a supported mechanism.">
</picture>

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
> The trust model is **reviewed repositories**, not untrusted pull requests. A container shares the kernel of the
> machine its engine runs on. `ow vm-run` makes that machine a disposable VM with a rootless engine
> ([guide](docs/operations/disposable-vm.md)); without it, replays share the engine you already have. The [threat model](docs/threat-model.md) names the control and the test behind each threat, prompt
> injection included.

Three more checks stand behind the boundary:

- **What is in each image.** Every recipe image has a CycloneDX inventory, read from inside it under the same
  boundary. The first OSV scan, of the 86 there were then, found advisories in every image, in locked packages and in the base images'
  own `pip`, `setuptools` and `wheel`. They inform an image's approval and do not block it: the images reproduce
  historical snapshots, and the boundary above protects the host
  ([ADR 0045](docs/decisions/0045-guest-image-inventory-and-scan.md), [scan](results/image-scan/README.md)).
- **A hostile project, end to end.** A synthetic project whose source and output give orders to an agent runs through
  a real job in containers, with a model scripted to obey every instruction it sees. Every forbidden request is
  refused before anything runs, nothing built at run time reaches a prompt, and the verifier refuses the decoy key
  the project asks for ([ADR 0041](docs/decisions/0041-hostile-fixtures.md), `tests/security/`).
- **Every terminal outcome, in CI.** On our own fixture projects, in containers, every CI run takes a recorded red run
  to a signed `mechanism_supported` and a replayed bundle, a failed transfer to a signed `order_witness_only`, a
  failed prediction to a changed next probe, two incidents that do not reproduce to `inconclusive`, and a stream
  from parallel workers to no incident at all (`tests/integration/container/test_outcomes_end_to_end.py`).

## Project status

| | Milestone | Goal | Where it stands |
|:--:|:--|:--|:--|
| ✅ | **0 · Validate** | Reproduce real pairs in full repositories | 71 of 154 screened repositories reproduce; maintainer interviews not done |
| ✅ | **1 · Vertical slice** | Record, replay and verify a mechanism end to end | signed mechanisms on 14 repositories; the verifier has no OS account of its own ([decision](docs/decisions/0057-the-verifier-shares-the-developers-account.md)) |
| ✅ | **2 · Runtime and retrieval** | Job ledger, budgets, crash recovery, code index | ledger, typed tools, provider contract, code index and its tools |
| 🚧 | **3 · Diagnostic intelligence** | Ranked search, hypothesis-driven probes | ranked search, attribute handles, observed changes; the 7B reading code is still to be measured ([#174](https://github.com/professor3333/OrderWitness/issues/174)) |
| ✅ | **4 · Reliability and security** | Isolation, offline execution, redaction, signed manifests | boundary probed from inside, a hostile project end to end, seccomp, image inventories, a disposable VM per run |
| 🚧 | **5 · Controlled evaluation** | Paired comparison against strong baselines | the locked set and its analysis are fixed; the comparison itself is next ([#122](https://github.com/professor3333/OrderWitness/issues/122)) |
| ✅ | **6 · Production integration** | GitHub check, webhook intake, backup and restore | shown end to end on an owned repository ([results](results/github-app-demonstration/README.md)) |
| 🚧 | **7 · Release** | Clean-machine reproduction, documentation, demo | 21 published clean-machine runs, releases since v0.1.0, a recorded demo; v1.0.0 waits for milestone 5 |

> [!WARNING]
> **The models do not add value yet.** The fixed policy finds every mechanism the verifier has supported, with no model
> call. Of 32 development incidents, 8 leave a model something to choose. There the 7B claimed the same three verified
> mechanisms as the fixed policy, with more replays and about 21 minutes of inference, and the 1.5B claimed none of
> them. Until a paired comparison on a locked set shows otherwise, the fixed policy stays the default
> ([results](results/job-loop-models/README.md), [model card](docs/model_card.md)).

Every item, with the result behind it, is in the [project status in detail](docs/status.md).

## Documentation

| | |
|:--|:--|
| **Understand it** | [Architecture](docs/architecture.md) · [Evaluation: every gate against what was measured](docs/evaluation.md) · [Threat model](docs/threat-model.md) · [Model card](docs/model_card.md) · [Dataset card](docs/dataset_card.md) |
| **See it work** | [parse_it](docs/case-studies/parse_it.md) and [identixone-python](docs/case-studies/identixone-python.md), step by step · [ljson](docs/case-studies/ljson.md), a mechanism the verifier rejected · [wcraas_common](docs/case-studies/wcraas_common.md), a partial verdict · [Evidence explorer](https://professor3333.github.io/OrderWitness/) |
| **Run it** | [Command reference](docs/commands.md) · Guides: [a second machine](docs/operations/second-machine.md), [the verifier's own account](docs/operations/verifier-account.md), [a GitHub App](docs/operations/github-app.md), [recording a CI run](docs/operations/recording-ci.md), [tracing a job](docs/operations/tracing.md), [the daily report](docs/operations/daily-report.md), [rolling back a release](docs/operations/rollback.md) |
| **Look it up** | [All documentation](docs/README.md) · [Design decisions](docs/decisions/README.md) · [Changelog](CHANGELOG.md) · [Published results](results/README.md) · [Project status in detail](docs/status.md) |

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
hand ([ADR 0010](docs/decisions/0010-hosted-reproduction-runner.md)).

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
- **Small samples.** 0 of 9 accepted controls still allows a false-acceptance rate up to 28% at 95% confidence.
- **Contamination is high.** Every incident is a public iPFlakies pair, and a model's training data is unknown.
- **The trust model is reviewed repositories.** It is not safe for untrusted pull requests, with or without the
  disposable VM, and a container shares its engine's kernel.
- **The verifier is a separate program, not a separate account.** It has its own key and repeats every trial, but a
  program running as the developer could read that key. Replay a bundle rather than trust its signature alone
  ([ADR 0057](docs/decisions/0057-the-verifier-shares-the-developers-account.md)).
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
