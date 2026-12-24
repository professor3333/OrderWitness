# Command reference

OrderWitness installs three commands: `ow`, the controller that investigates; `ow-verifier`, the independent verifier
that alone signs verdicts; and `ow-curate`, which screens new benchmark incidents. Every command takes `--help`.

**Exit status.** Each command exits `0` or `1` as its row says, `2` when its input is rejected, and `3` when the
replay infrastructure or GitHub fails. Add `--json report.json` to keep the full per-trial report. `ow investigate`
and `ow-verifier verify` take `--trace PATH`, which appends their OpenTelemetry spans to a local file
([ADR 0038](decisions/0038-traces.md)). `--unsandboxed-local --python PATH` runs replays on your machine instead,
for trusted projects only.

**Contents:** [Investigate an incident](#investigate-an-incident) · [Get a signed verdict and share it](#get-a-signed-verdict-and-share-it) · [Run and inspect a job ledger](#run-and-inspect-a-job-ledger) · [Take incidents from GitHub](#take-incidents-from-github) · [Check a machine and compare](#check-a-machine-and-compare) · [Curate the benchmark](#curate-the-benchmark)

## Investigate an incident

Confirm a recorded failure, find the polluter, and test what it changed.

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow collect` | Lists node IDs in pytest's natural order without running them | collection complete | errors or no tests |
| `ow confirm` | Victim alone ×3, then the full captured order ×3 | incident confirmed | not confirmed |
| `ow search` | Narrows the captured order to a 1-minimal failing prefix, one replay per probe; `--strategy ranked` tests static suspects first; `--ledger` pays for each replay in the job ledger and resumes | polluter found | interaction, budget exhausted or not reproducible |
| `ow witness` | Victim alone ×3, then polluter → victim ×3 | order witness established | not established |
| `ow investigate` | Runs one incident as a ledger job: the references, a ranked search, one observing replay of the pair, then restores of what the polluter changed, chosen by the fixed policy or, when given, a pinned local model; `--replay` shows a finished job from its ledger with nothing run; `--delivery` runs a captured delivery against its commit's snapshot on the image `--profiles` approves for the repository, refusing a stored file that changed or an image the commit's dependencies no longer fit ([guide](operations/github-app.md#8-run-the-delivery-as-a-job)) | a claim frozen for the verifier | closed without a claim |
| `ow verify` | Five arms ×3: alone, pair, restore, sham, transfer. Unsigned, for exploration | mechanism supported | order witness only or inconclusive |

## Get a signed verdict and share it

Freeze a claim, have the independent verifier replay and sign it, and hand the maintainer a bundle that replays offline.

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow freeze` | Pins polluter, victim and handle to the source tree digest and the image ID | candidate written |  |
| `ow-verifier verify` | Re-checks the tree, runs the five arms with its own seed, signs the verdict | mechanism supported | order witness only, inconclusive or stale |
| `ow check` | Checks a verdict's signature with the verifier's public key alone | authentic | rejected |
| `ow export` | Packages a signed verdict with its candidate, key, report and replay recipe | bundle written |  |
| `ow replay` | Checks a bundle, then re-runs its five arms against the same source tree | verdict reproduced | different verdict, or not the verdict's source tree |
| `ow review` | Appends the owner's decision to the bundle's log, or shows the log | recorded |  |
| `ow-verifier init` | Creates the verifier's Ed25519 signing key in its own directory, readable by its owner only; ideally run under the verifier's own OS account ([guide](operations/verifier-account.md)) | key created |  |
| `ow-verifier public-key` | Prints the public key that checks this verifier's verdicts, to publish beside them | printed |  |
| `ow-verifier doctor` | Checks that the verifier can sign and is kept apart from the controller: its key exists and belongs to its own account, the container engine answers, and with `--controller-user NAME` the controller runs as another account | every check passed | a check failed |

## Run and inspect a job ledger

Every paid step of a job goes through a SQLite ledger. These commands read it, stop a job, and keep it safe.

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow status` | Reads a job ledger without changing it, even while a job runs: every run's phase and spending, or one run's lease, spending against every limit, attempts, what is in flight and how it closed; `--events` adds its event log, and `--deliveries` lists the stored webhook deliveries with their answers and fetches, and `--checks` the approved checks and what was posted | the ledger was read |  |
| `ow report` | Reports on a job ledger's last `--hours` (default 24) without changing it: its runs, leases and what is in flight as they stand, then the deliveries, runs, attempts and their charge, replays per image and decisions per pinned model with p50/p95 times, read from the receipts without their output; it ends with what needs attention ([guide](operations/daily-report.md)) | nothing needs attention | a lease ended with attempts in flight, an attempt was lost, a receipt is missing or changed, failing replays rose, or a check has no answer |
| `ow cancel` | Records a request to cancel a ledger run: its job stops before the next replay or model call, freezes nothing and closes the run as cancelled. A run no worker holds is closed at once, with what it left open settled | the run is closed as cancelled | a worker still holds it, and will close it |
| `ow backup` | Copies a job ledger, with SQLite's backup API so the copy is consistent while a job runs, and the receipts beside it into a new directory; every receipt and frozen claim the ledger committed must be there with its digest | a whole backup |  |
| `ow restore` | Rebuilds a ledger from a backup at a new path, after checking every file against its manifest, then cancels each run that could still spend, so the copy never pays again for steps the original may have taken | every run settled | a run waits for a lease recorded in the backup |
| `ow purge` | Lists the guest output kept beside a ledger's receipts once its replay settled at least `--days` ago (default 7), by the ledger's own record; `--remove` removes it, and the job still replays | none that old left | some listed, or a removal refused |
| `ow traces` | Summarizes a trace file that `--trace` wrote: each span's count, errors and p50/p95 durations, phase changes, and the decisions, tool calls and replays paid, repeated, refused or answered from the record ([guide](operations/tracing.md)) | read |  |

## Take incidents from GitHub

A GitHub App turns a project's own red CI run into a job, and posts an approved finding back as a neutral check ([guide](operations/github-app.md)).

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow capture` | Turns a project's own recorded CI run into an incident: the run's first failing test, every test that ran before it and the failure's signature, with the repository and commit given on the command line ([guide](operations/recording-ci.md)) | an incident was written | no incident, and why |
| `ow intake` | Judges one GitHub webhook delivery, given as its raw body and headers, as the listener will: the size and `X-Hub-Signature-256` before parsing, then the installation allowlist, the event, a failed run, a fork and the SHA; a signed answer is stored in the ledger before it is given, and the same delivery gets the same answer | recorded or ignored | refused |
| `ow serve` | Listens for GitHub webhook deliveries on a loopback address, one request at a time, and judges each as `ow intake` does; the response is the status code alone, and each answer is printed as one line ([guide](operations/github-app.md)) | stopped with Ctrl-C |  |
| `ow pull` | Reads the GitHub App's own delivery log with its JWT and judges each delivery not yet stored as `ow serve` would, once its compactly re-serialized payload carries the logged signature, so nothing has to listen; `ow work --pull-secret-file` pulls at the start of each pass ([guide](operations/github-app.md#or-pull-with-nothing-listening), [ADR 0042](decisions/0042-pulling-deliveries.md)) | every new delivery recorded or ignored | a delivery refused, or GitHub refused the request; GitHub unreachable (exit 3) |
| `ow fetch` | Fetches the stream each recorded delivery's run kept, as a GitHub App with Actions read: a token for that one repository, exactly one `orderwitness-events` artifact of the delivery's run, repository and commit, bounded and opened in memory, then captured as `ow capture` does; the outcome is recorded once ([guide](operations/github-app.md#6-fetch-a-recorded-runs-stream)) | every recorded delivery fetched | GitHub could not be reached (exit 3), nothing recorded |
| `ow snapshot` | Downloads the source of each captured delivery's commit as the App, with a token limited to that repository and Contents read, and keeps it read-only beside the ledger under its tree digest, only if the archive is that commit, within bounds, and holds only files, directories and symlinks that stay in the tree ([guide](operations/github-app.md#7-snapshot-the-commits-source)) | snapshotted, refused (tried again), or the archive's fault | GitHub unreachable (exit 3); a missing tree that no longer matches (exit 1) |
| `ow work` | Takes recorded deliveries through `ow fetch`, `ow snapshot` and `ow investigate --delivery` in one pass, or one pass every `--every` seconds: a delivery the profiles do not admit yet is reported once and kept; nothing is published and no model asked; one worker per ledger ([guide](operations/github-app.md#steps-6-to-8-as-deliveries-arrive)) | pass done, or stopped | another worker holds the ledger (exit 2); GitHub or the engine failed during a single pass (exit 3) |
| `ow approve-check` | Prints the advisory check a signed bundle would post to the commit it describes, and records the owner's approval of exactly that check, by its digest, for 1 to 168 hours; only an accepted finding can be approved ([guide](operations/github-app.md#9-publish-a-finding-as-a-check)) | approved | not approved, and why |
| `ow publish-check` | Posts an approved check once, as the project's GitHub App, completed and always neutral, with a token limited to the allowlisted repository and checks: write, and only while its commit is on a branch it was tested on; the ledger records it before GitHub is asked, and a lost answer is looked up before posting again | posted, found or already published | not published, and why; GitHub unreachable (exit 3) |

## Check a machine and compare

Before a machine runs jobs, and for the paired comparison.

| Command | What it does | Exit `0` | Exit `1` |
|:--|:--|:--|:--|
| `ow doctor` | Checks this machine before it runs jobs: the engine answers and applies seccomp (running as root is a warning), and the guests' seccomp profile is the pinned one. With `--image`, a canary inside the image reports what a guest gets, against what the runner sets: user, capabilities, `no_new_privs`, seccomp, a refused `process_vm_readv`, read-only root and project, loopback only, no name resolution, the process and memory limits. With `--weights`, a model's file and the llama-server build must be the pin's ([ADR 0048](decisions/0048-doctor.md)) | nothing failed | a check failed |
| `ow sweep` | Lists the labelled containers left by a run that was killed outright, old enough that no live run owns them; `--remove` removes them | none left | some listed, or a removal refused |
| `ow model-smoke` | Asks a pinned local model fixed synthetic decisions through the job's grammar and records how many it got right, its prompt and generation speed, and its memory; the weights must be the pinned file and `llama-server` the pinned build ([guide](../README.md#development)) | the record was written |  |
| `ow compare` | Compares two arms on the same incidents from a table of outcomes ([ADR 0049](decisions/0049-paired-analysis.md)): each arm's rate of supported mechanisms, the paired difference with a percentile bootstrap interval over repositories, the decision that interval and a declared margin give, the incidents where the arms disagree, the estimate without each repository, paired medians of replays and runner seconds, false claims on controls with their upper bound, and cost per supported mechanism, undefined when none is supported ([trial on development runs](../results/paired-analysis/README.md)) | the comparison was made |  |
| `ow existing-tool` | Runs the pinned detect-test-pollution on the captured order, in the same container boundary, for the paired comparison | it named a polluter | it did not, or it was not run |
## Curate the benchmark

Curators bring up new benchmark incidents with `ow-curate`, following the pre-registered protocol in
[ADR 0008](decisions/0008-pre-registered-screening.md). Candidate projects run only in containers.

| Command | What it does |
|:--|:--|
| `ow-curate sample` | Draws a seeded screening order from the iPFlakies `Minimized.csv`, after checking the file's digest |
| `ow-curate survey` | Gathers a fetched project's recipe facts as JSON, reading its files as data |
| `ow-curate draft` | Drafts an incident from a recorded pair, in a container: an order that keeps the pair and plausible unrelated tests, replayed to check it fails |
| `ow-curate control` | Drafts a negative control of a declared kind and checks it by replay ([ADR 0023](decisions/0023-locked-evaluation-set.md)) |
| `ow-curate record` | Appends the next repository's screening outcome to the ledger, in order, with its reason |
| `ow-curate summary` | The screening yield so far |
| `ow-curate inventory` | Reads what is installed in each recipe image, from inside it, and writes the recipe's CycloneDX inventory ([ADR 0045](decisions/0045-guest-image-inventory-and-scan.md)) |
| `ow-curate scan` | Asks OSV about every package in the recipe inventories |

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
