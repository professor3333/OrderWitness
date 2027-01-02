# Command reference

OrderWitness installs three commands: `ow`, the controller that investigates; `ow-verifier`, the independent verifier
that alone signs verdicts; and `ow-curate`, which screens new benchmark incidents. Every command takes `--help`, and
each program's `--help` lists its commands in this page's order.

**Exit status.** Each command exits `0` or `1` as its entry says, `2` when its input is rejected, and `3` when the
replay infrastructure or GitHub fails. Add `--json report.json` to keep the full per-trial report. `ow investigate`
and `ow-verifier verify` take `--trace PATH`, which appends their OpenTelemetry spans to a local file
([ADR 0038](decisions/0038-traces.md)). `--unsandboxed-local --python PATH` runs replays on your machine instead,
for trusted projects only.

**Contents**

- [Investigate an incident](#investigate-an-incident): [`collect`](#ow-collect) · [`confirm`](#ow-confirm) ·
  [`search`](#ow-search) · [`witness`](#ow-witness) · [`investigate`](#ow-investigate) · [`verify`](#ow-verify)
- [Get a signed verdict and share it](#get-a-signed-verdict-and-share-it): [`freeze`](#ow-freeze) ·
  [`ow-verifier verify`](#ow-verifier-verify) · [`check`](#ow-check) · [`export`](#ow-export) ·
  [`replay`](#ow-replay) · [`review`](#ow-review) · [`ow-verifier init`](#ow-verifier-init) ·
  [`ow-verifier public-key`](#ow-verifier-public-key) · [`ow-verifier doctor`](#ow-verifier-doctor)
- [Run and inspect a job ledger](#run-and-inspect-a-job-ledger): [`status`](#ow-status) · [`report`](#ow-report) ·
  [`cancel`](#ow-cancel) · [`backup`](#ow-backup) · [`restore`](#ow-restore) · [`purge`](#ow-purge) ·
  [`traces`](#ow-traces)
- [Take incidents from GitHub](#take-incidents-from-github): [`capture`](#ow-capture) · [`intake`](#ow-intake) ·
  [`serve`](#ow-serve) · [`pull`](#ow-pull) · [`fetch`](#ow-fetch) · [`snapshot`](#ow-snapshot) · [`work`](#ow-work) ·
  [`approve-check`](#ow-approve-check) · [`publish-check`](#ow-publish-check)
- [Check a machine and compare](#check-a-machine-and-compare): [`doctor`](#ow-doctor) · [`sweep`](#ow-sweep) ·
  [`vm-build`](#ow-vm-build) · [`vm-run`](#ow-vm-run) · [`model-smoke`](#ow-model-smoke) ·
  [`compare`](#ow-compare) · [`existing-tool`](#ow-existing-tool)
- [Curate the benchmark](#curate-the-benchmark): `ow-curate` `sample` · `survey` · `system-lock` · `draft` · `control` · `record` ·
  `summary` · `inventory` · `scan`

## Investigate an incident

Confirm a recorded failure, find the polluter, and test what it changed.

### `ow collect`

Lists node IDs in pytest's natural order without running them.

- `--source-root src` puts a project directory on the import path, for a package kept there. An incident names its own.
- `--installed NAME==VERSION` lets tests see the project's own package as installed, for code that looks itself up
  ([ADR 0054](decisions/0054-the-projects-own-metadata.md)). An incident names its own.

**Exit status:** `0` collection complete · `1` errors or no tests

### `ow confirm`

Runs the victim alone ×3, then the full captured order ×3.

**Exit status:** `0` incident confirmed · `1` not confirmed

### `ow search`

Narrows the captured order to a 1-minimal failing prefix, one replay per probe.

- `--strategy ranked` tests static suspects first.
- `--ledger` pays for each replay in the job ledger and resumes.

**Exit status:** `0` polluter found · `1` interaction, budget exhausted or not reproducible

### `ow witness`

Runs the victim alone ×3, then polluter → victim ×3.

**Exit status:** `0` order witness established · `1` not established

### `ow investigate`

Runs one incident as a ledger job: the references, a ranked search, one observing replay of the pair, then restores of
what the polluter changed, chosen by the fixed policy or, when given, a pinned local model.

- `--replay` shows a finished job from its ledger with nothing run.
- `--delivery` runs a captured delivery against its commit's snapshot on the image `--profiles` approves for the
  repository, refusing a stored file that changed or an image the commit's dependencies no longer fit
  ([guide](operations/github-app.md#8-run-the-delivery-as-a-job)).

**Exit status:** `0` a claim frozen for the verifier · `1` closed without a claim

### `ow verify`

Five arms ×3: alone, pair, restore, sham, transfer. Unsigned, for exploration.

**Exit status:** `0` mechanism supported · `1` order witness only or inconclusive

## Get a signed verdict and share it

Freeze a claim, have the independent verifier replay and sign it, and hand the maintainer a bundle that replays offline.

### `ow freeze`

Pins polluter, victim and handle to the source tree digest and the image ID.

**Exit status:** `0` candidate written

### `ow-verifier verify`

Re-checks the tree, runs the five arms with its own seed, and signs the verdict.

**Exit status:** `0` mechanism supported · `1` order witness only, inconclusive or stale

### `ow check`

Checks a verdict's signature with the verifier's public key alone.

**Exit status:** `0` authentic · `1` rejected

### `ow export`

Packages a signed verdict with its candidate, key, report and replay recipe.

**Exit status:** `0` bundle written

### `ow replay`

Checks a bundle, then re-runs its five arms against the same source tree.

**Exit status:** `0` verdict reproduced · `1` different verdict, or not the verdict's source tree

### `ow review`

Appends the owner's decision to the bundle's log, or shows the log.

**Exit status:** `0` recorded

### `ow-verifier init`

Creates the verifier's Ed25519 signing key in its own directory, readable by its owner only. Ideally, run it under the
verifier's own OS account ([guide](operations/verifier-account.md)).

**Exit status:** `0` key created

### `ow-verifier public-key`

Prints the public key that checks this verifier's verdicts, to publish beside them.

**Exit status:** `0` printed

### `ow-verifier doctor`

Checks that the verifier can sign and is kept apart from the controller:

- its key exists and belongs to its own account;
- the container engine answers;
- with `--controller-user NAME`, the controller runs as another account.

**Exit status:** `0` every check passed · `1` a check failed

## Run and inspect a job ledger

Every paid step of a job goes through a SQLite ledger. These commands read it, stop a job, and keep it safe.

### `ow status`

Reads a job ledger without changing it, even while a job runs: every run's phase and spending, or one run's lease,
spending against every limit, attempts, what is in flight and how it closed.

- `--events` adds its event log.
- `--deliveries` lists the stored webhook deliveries with their answers and fetches.
- `--checks` lists the approved checks and what was posted.

**Exit status:** `0` the ledger was read

### `ow report`

Reports on a job ledger's last `--hours` (default 24) without changing it:

- its runs, leases and what is in flight, as they stand;
- then the deliveries, runs, attempts and their charge;
- replays per image, and decisions per pinned model with p50/p95 times, read from the receipts without their output.

It ends with what needs attention ([guide](operations/daily-report.md)).

**Exit status:** `0` nothing needs attention · `1` a lease ended with attempts in flight, an attempt was lost, a
receipt is missing or changed, failing replays rose, or a check has no answer

### `ow cancel`

Records a request to cancel a ledger run: its job stops before the next replay or model call, freezes nothing and
closes the run as cancelled. A run no worker holds is closed at once, with what it left open settled.

**Exit status:** `0` the run is closed as cancelled · `1` a worker still holds it, and will close it

### `ow backup`

Copies a job ledger, with SQLite's backup API so the copy is consistent while a job runs, and the receipts beside it
into a new directory. Every receipt and frozen claim the ledger committed must be there with its digest.

**Exit status:** `0` a whole backup

### `ow restore`

Rebuilds a ledger from a backup at a new path, after checking every file against its manifest. It then cancels each
run that could still spend, so the copy never pays again for steps the original may have taken.

**Exit status:** `0` every run settled · `1` a run waits for a lease recorded in the backup

### `ow purge`

Lists the guest output kept beside a ledger's receipts once its replay settled at least `--days` ago (default 7), by
the ledger's own record.

- `--remove` removes it, and the job still replays.

**Exit status:** `0` none that old left · `1` some listed, or a removal refused

### `ow traces`

Summarizes a trace file that `--trace` wrote: each span's count, errors and p50/p95 durations, phase changes, and the
decisions, tool calls and replays paid, repeated, refused or answered from the record
([guide](operations/tracing.md)).

**Exit status:** `0` read

## Take incidents from GitHub

A GitHub App turns a project's own red CI run into a job, and posts an approved finding back as a neutral check ([guide](operations/github-app.md)).

### `ow capture`

Turns a project's own recorded CI run into an incident: the run's first failing test, every test that ran before it
and the failure's signature, with the repository and commit given on the command line
([guide](operations/recording-ci.md)). The project directories the run imported from, such as `src`, come from the
stream too ([ADR 0050](decisions/0050-source-roots.md)), and so do its own installed packages
([ADR 0054](decisions/0054-the-projects-own-metadata.md)).

**Exit status:** `0` an incident was written · `1` no incident, and why

### `ow intake`

Judges one GitHub webhook delivery, given as its raw body and headers, as the listener will: the size and
`X-Hub-Signature-256` before parsing, then the installation allowlist, the event, a failed run, a fork and the SHA. A
signed answer is stored in the ledger before it is given, and the same delivery gets the same answer.

**Exit status:** `0` recorded or ignored · `1` refused

### `ow serve`

Listens for GitHub webhook deliveries on a loopback address, one request at a time, and judges each as `ow intake`
does. The response is the status code alone, and each answer is printed as one line
([guide](operations/github-app.md)).

**Exit status:** `0` stopped with Ctrl-C

### `ow pull`

Reads the GitHub App's own delivery log with its JWT and judges each delivery not yet stored as `ow serve` would, once
its compactly re-serialized payload carries the logged signature, so nothing has to listen
([guide](operations/github-app.md#or-pull-with-nothing-listening), [ADR 0042](decisions/0042-pulling-deliveries.md)).

- `ow work --pull-secret-file` pulls at the start of each pass.

**Exit status:** `0` every new delivery recorded or ignored · `1` a delivery refused, or GitHub refused the request ·
`3` GitHub unreachable

### `ow fetch`

Fetches the stream each recorded delivery's run kept, as a GitHub App with Actions read: a token for that one
repository, exactly one `orderwitness-events` artifact of the delivery's run, repository and commit, bounded and opened
in memory, then captured as `ow capture` does. The outcome is recorded once
([guide](operations/github-app.md#6-fetch-a-recorded-runs-stream)).

**Exit status:** `0` every recorded delivery fetched · `3` GitHub could not be reached, nothing recorded

### `ow snapshot`

Downloads the source of each captured delivery's commit as the App, with a token limited to that repository and
Contents read. It keeps the source read-only beside the ledger under its tree digest, only if the archive is that
commit, within bounds, and holds only files, directories and symlinks that stay in the tree
([guide](operations/github-app.md#7-snapshot-the-commits-source)).

**Exit status:** `0` snapshotted, refused (tried again), or the archive's fault · `1` a missing tree that no longer
matches · `3` GitHub unreachable

### `ow work`

Takes recorded deliveries through `ow fetch`, `ow snapshot` and `ow investigate --delivery` in one pass, or one pass
every `--every` seconds ([guide](operations/github-app.md#steps-6-to-8-as-deliveries-arrive)).

- A delivery the profiles do not admit yet is reported once and kept.
- Nothing is published and no model asked.
- One worker per ledger.

**Exit status:** `0` pass done, or stopped · `2` another worker holds the ledger · `3` GitHub or the engine failed
during a single pass

### `ow approve-check`

Prints the advisory check a signed bundle would post to the commit it describes, and records the owner's approval of
exactly that check, by its digest, for 1 to 168 hours. Only an accepted finding can be approved
([guide](operations/github-app.md#9-publish-a-finding-as-a-check)).

**Exit status:** `0` approved · `1` not approved, and why

### `ow publish-check`

Posts an approved check once, as the project's GitHub App, completed and always neutral, with a token limited to the
allowlisted repository and checks: write, and only while its commit is on a branch it was tested on. The ledger
records it before GitHub is asked, and a lost answer is looked up before posting again.

**Exit status:** `0` posted, found or already published · `1` not published, and why · `3` GitHub unreachable

## Check a machine and compare

Before a machine runs jobs, and for the paired comparison.

### `ow doctor`

Checks this machine before it runs jobs: the engine answers and applies seccomp (running as root is a warning), and
the guests' seccomp profile is the pinned one ([ADR 0048](decisions/0048-doctor.md)).

- With `--image`, a canary inside the image reports what a guest gets, against what the runner sets: user,
  capabilities, `no_new_privs`, seccomp, a refused `process_vm_readv`, read-only root and project, loopback only, no
  name resolution, the process and memory limits.
- With `--weights`, a model's file and the llama-server build must be the pin's.

**Exit status:** `0` nothing failed · `1` a check failed

### `ow sweep`

Lists the labelled containers left by a run that was killed outright, old enough that no live run owns them.

- `--remove` removes them.

**Exit status:** `0` none left · `1` some listed, or a removal refused

### `ow vm-build`

Builds the base virtual machine that `ow vm-run` clones: a pinned Debian with a rootless container engine, made with
[Lima](https://lima-vm.io) and then stopped. It is needed once per version of the VM's template
([ADR 0056](decisions/0056-a-disposable-vm-for-each-run.md), [guide](operations/disposable-vm.md)).

**Exit status:** `0` the base is ready

### `ow vm-run`

Runs a command on this machine with a fresh clone of the base as its container engine, and deletes the clone
afterwards: `ow vm-run --share PROJECT --images IMAGES.tar -- ow confirm …`. Before anything of a project's is in it,
the clone is sealed from the network and from `sudo`, and set to power itself off.

- `--share DIR` shares a directory with the VM, read-only. Nothing else is shared but a scratch directory of the run's
  own.
- `--images FILE` loads an archive made with `docker save`. An image's ID can change on loading, so freeze a claim in
  the VM if it is to be verified there ([guide](operations/disposable-vm.md#each-time-put-ow-vm-run-in-front)).
- `--limit SECONDS` stops the command and deletes the VM, after 30 minutes unless it says otherwise.
- `--json FILE` records what the VM was, the seal's checks and how long each step took.

**Exit status:** the command's own · `3` the VM failed, or the limit was reached

### `ow model-smoke`

Asks a pinned local model fixed synthetic decisions through the job's grammar and records how many it got right, its
prompt and generation speed, and its memory. The weights must be the pinned file and `llama-server` the pinned build
([guide](../README.md#development)).

**Exit status:** `0` the record was written

### `ow compare`

Compares two arms on the same incidents from a table of outcomes ([ADR 0049](decisions/0049-paired-analysis.md)):

- each arm's rate of supported mechanisms;
- the paired difference, with a percentile bootstrap interval over repositories;
- the decision that interval and a declared margin give;
- the incidents where the arms disagree;
- the estimate without each repository;
- paired medians of replays and runner seconds;
- false claims on controls, with their upper bound;
- cost per supported mechanism, undefined when none is supported.

See the [trial on development runs](../results/paired-analysis/README.md).

**Exit status:** `0` the comparison was made

### `ow existing-tool`

Runs the pinned detect-test-pollution on the captured order, in the same container boundary, for the paired
comparison.

**Exit status:** `0` it named a polluter · `1` it did not, or it was not run

## Curate the benchmark

Curators bring up new benchmark incidents with `ow-curate`, following the pre-registered protocol in
[ADR 0008](decisions/0008-pre-registered-screening.md). Candidate projects run only in containers.

| Command | What it does |
|:--|:--|
| `ow-curate sample` | Draws a seeded screening order from the iPFlakies `Minimized.csv`, after checking the file's digest |
| `ow-curate survey` | Gathers a fetched project's recipe facts as JSON, reading its files as data |
| `ow-curate system-lock` | Locks the Debian packages a guest image needs, such as `git`, by archive and SHA-256 for both architectures ([ADR 0055](decisions/0055-system-packages-in-guest-images.md)) |
| `ow-curate draft` | Drafts an incident from a recorded pair, in a container: an order that keeps the pair and plausible unrelated tests, replayed to check it fails |
| `ow-curate control` | Drafts a negative control of a declared kind and checks it by replay ([ADR 0023](decisions/0023-locked-evaluation-set.md)) |
| `ow-curate record` | Appends the next repository's screening outcome to the ledger, in order, with its reason |
| `ow-curate summary` | The screening yield so far |
| `ow-curate inventory` | Reads what is installed in each recipe image, from inside it, and writes the recipe's CycloneDX inventory ([ADR 0045](decisions/0045-guest-image-inventory-and-scan.md)) |
| `ow-curate scan` | Asks OSV about every package in the recipe inventories |

```bash
uv run ow-curate sample --seed 20261206 --out sample.json   # verified CSV, seeded order
uv run ow-curate survey workspaces/<project>                 # recipe facts, read as data
uv run ow-curate system-lock git --base <image@sha256:...> --snapshot 20230801T000000Z --out system.lock
uv run ow-curate draft --project workspaces/<project> --container <image> ... --out incident.json
uv run ow confirm --project workspaces/<project> --incident incident.json --container <image>
uv run ow-curate control --kind fails_alone --project workspaces/<project> --container <image> ... --out control.json
uv run ow-curate record --sample sample.json --ledger records.jsonl --position N --status ...
uv run ow-curate summary --sample sample.json --ledger records.jsonl
uv run ow-curate inventory --jobs 3                          # each recipe image's inventory, read from inside
uv run ow-curate scan --out results/image-scan/<date>/report.json   # ask OSV about every inventoried package
```
