# Architecture

How OrderWitness is built: the processes, the boundaries between them, and what each component guarantees. The
[README](../README.md#how-it-works) shows the experiment each claim rests on; the
[design decisions](decisions/) record why each part is the way it is.

## Processes and trust boundaries

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/trust-dark.svg">
  <img src="assets/trust-light.svg" width="100%" alt="The three processes. The controller, ow, proposes: it sends the guest the exact order and reads back JSON-lines events, and sends the verifier a frozen candidate, nothing else. The guest, a fresh container on the project's own Python with a read-only source and no network, runs the tests. The verifier, a separate program with its own key, runs a fresh container for every trial and returns a signed verdict that anyone can check with the public key alone.">
</picture>

- **The controller** (`ow`, Python 3.12) proposes. It runs replays through a runner, reads only the recorder's event
  stream, validated against strict schemas, and pays for every replay and model call in the job ledger.
- **The guest** is a disposable container on the project's own interpreter. A dependency-free pytest plugin records
  what pytest actually ran. Guest output is untrusted data.
- **The verifier** (`ow-verifier`) accepts. It is a separate program with its own Ed25519 key. It receives only a
  frozen candidate, re-checks the source tree, draws its own seed, runs all five arms itself, and signs the verdict.
  A test keeps the controller from importing its key or signing code.

Captured state values never leave the guest, or the verifier's memory-only transfer channel. The controller and any
model see handles, outcomes and change flags, never values.

## Isolation, verified from inside the guest

Every trial gets a fresh, locked-down container, and each boundary is checked by a probe inside the guest that tries
to break it. The same probe project run with the unsandboxed local runner is the negative control: it shows that the
probes catch a missing boundary.

| Probe | Local, no isolation | Container |
|:--|:--:|:--:|
| network unreachable | ❌ | ✅ |
| DNS does not resolve | ❌ | ✅ |
| project source read-only | ❌ | ✅ |
| root filesystem read-only | ✅ | ✅ |
| `/tmp` writable | ✅ | ✅ |
| no new file in the output directory | ❌ | ✅ |
| file size limit at the scratch size | ❌ | ✅ |
| runs as the unprivileged guest user | ❌ | ✅ |
| no capabilities remain | ❌ | ✅ |
| privileges cannot be regained | ❌ | ✅ |
| seccomp filter active | ❌ | ✅ |
| reading process memory refused (`process_vm_readv`) | ❌ | ✅ |
| process limit enforced | ❌ | ✅ |
| memory limit enforced, no swap | ❌ | ✅ |
| CPU limit enforced | ❌ | ✅ |
| host environment absent | ✅ | ✅ |
| absolute symlink to a host file unreadable | ❌ | ✅ |
| relative symlink out of the project unreadable | ❌ | ✅ |
| container engine socket absent | ❌ | ✅ |

The seccomp profile is the engine's default less fourteen syscalls, among them `ptrace` and `process_vm_readv`
([ADR 0046](decisions/0046-guest-seccomp-profile.md)). The memory-read probe is the one that tells the two apart: the
engine default allows the read on any current kernel.

> [!WARNING]
> The trust model is **reviewed repositories**, not untrusted pull requests. A container shares the kernel of the
> machine its engine runs on, and [ADR 0002](decisions/0002-container-isolation-for-replays.md) lists the known gaps.

**A disposable VM around the engine** is optional. `ow vm-run` runs any command on the host with a fresh virtual machine
as its container engine, and deletes the machine afterwards ([ADR 0056](decisions/0056-a-disposable-vm-for-each-run.md)).
The engine inside is rootless. Before an image or any project code is in the VM, it is sealed and checked from inside:
no network, no `sudo`, a timer that powers it off, and a host that refuses writes to its read-only shares. The runner
and its flags are the same either way, so the table above holds in the VM too.

## Components

Grouped in the order an incident meets them:

- [From a red CI run to a job](#from-a-red-ci-run-to-a-job): recorder, capture, intake, fetch, snapshot, admit, worker
- [Replays](#replays): incident model, recipes, container runner, local runner, strict classifier
- [Finding the polluter](#finding-the-polluter): polluter search, ranked search
- [The job](#the-job): job ledger, tool interface, model boundary, local model, job loop
- [Verifying and publishing](#verifying-and-publishing): mechanism verifier, independent verifier, evidence bundles,
  check
- [Operating and measuring](#operating-and-measuring): traces, report, doctor, paired analysis

### From a red CI run to a job

**Recorder.** A dependency-free pytest plugin that runs inside the guest. It records the actual order, every phase
outcome and a normalized failure signature, and enforces an exact order or refuses to run. Messages are hashed, never
exported. Tested in CI under Python 3.8 (pytest 3.0, 4.6 and 6.2) and 3.12 (pytest 9), and run unchanged on Python 3.6
(pytest 5.2) in a real project.

**Capture.** `ow capture` turns the recorder's stream from a project's own whole serial run, such as a red CI job,
into an incident with provenance `captured`: the first failing test, every test that ran before it and the failure's
signature. The repository and commit are given, never read from the stream; a parallel run, a cut-short session or an
earlier test that did not pass gives a reason and no incident ([ADR 0033](decisions/0033-captured-incidents.md)).

**Intake.** `ow intake` judges one GitHub webhook delivery: its size and HMAC signature before it is parsed, then an
allowlist of installations, one repository each, and only a failed run of that repository's own code is recorded;
every signed answer is stored in the ledger's deliveries table before it is given, so a redelivery gets the same
answer ([ADR 0031](decisions/0031-webhook-intake.md)). `ow serve` receives deliveries on a loopback address, one
bounded request at a time, and answers with the status code alone ([ADR 0032](decisions/0032-webhook-listener.md)).

**Fetch.** `ow fetch` downloads, as a GitHub App, the stream a recorded delivery's run kept and captures it. The token
is limited to that repository and Actions read and lives in memory; the artifact must be the delivery's run,
repository and commit, and the archive is bounded and opened in memory. Each outcome is recorded once in the ledger,
and an outage records nothing ([ADR 0034](decisions/0034-fetching-a-recorded-stream.md)).

**Snapshot.** `ow snapshot` downloads each captured commit's archive with a token for one repository and Contents
read, checks it is that commit and that every entry stays in the tree before writing any, and keeps the tree read-only
beside the ledger under its digest, for a job's `--project` ([ADR 0036](decisions/0036-commit-snapshots.md)).

**Admit.** `ow investigate --delivery` runs a captured delivery as a job: its incident and its commit's snapshot come
from the ledger and are checked against their digests, and the image is the one the owner's profile approves for the
repository, by content ID, only if the commit kept every dependency file it was built from
([ADR 0037](decisions/0037-jobs-from-deliveries.md)).

**Worker.** `ow work` takes recorded deliveries through fetch, snapshot and each admitted delivery's fixed-policy job,
once or every N seconds, through the same code as the three commands. It holds a lock so one worker runs per ledger,
reports a delivery not yet admitted instead of failing, and never publishes or asks a model
([ADR 0040](decisions/0040-delivery-worker.md)).

### Replays

**Incident model.** Strict, frozen schemas with provenance labels and an allowlisted test environment that rejects
credential-like and reserved names.

**Recipes.** Digest-pinned, hash-locked guest images for real projects, with source provenance and no redistributed
source.

**Container runner.** One fresh, locked-down container per trial, from a locally built image that is never pulled at
run time. Killed and removed on timeout, and the image ID is recorded on every receipt. An incident can ask for a
writable scratch copy of the source in the run's bounded tmpfs, so tests that write into their working directory work
while the source stays read-only. An incident also names its source roots, such as `src`, which go on the import path
after the recorder, because the guest never installs the project
([ADR 0050](decisions/0050-source-roots.md)). For the same reason it can name the project's own packages, which tests
then see as installed, by name and version only ([ADR 0054](decisions/0054-the-projects-own-metadata.md)).

**Local runner.** The same protocol in a fresh local process with a fixed environment, for trusted projects.

**Strict classifier.** Every trial is `pass`, `target_fail`, `other_fail` or `invalid` with a typed reason.

### Finding the polluter

**Polluter search.** Order-preserving delta debugging over the captured order: chunks, complements, refining
granularity, with a cache and a replay budget. Copes with cleaners, reports interactions, and is 1-minimal when it
finishes.

**Ranked search.** A static `ast` reading of each earlier test (never imported or run) finds environment writes,
imported attributes and module globals it changes, one hop into helpers. Predecessors are scored, and the strongest
suspect sets are tested first, as recorded hypotheses, before narrowing.

- On four development incidents it needed 3 replays where plain narrowing needed 7–8.
- On nine held-out incidents it won twice (3 against 6, 6 against 7) and tied seven times; those nine then informed a
  revision of the reading.
- On twenty-four fresh held-out incidents the revised ranking won six times (5 against 7, 3 against 4, 6 against 7, 5
  against 8, 5 against 8, 3 against 8), tied seventeen times and lost once, by one replay, to a suspect that really
  writes shared state the victim does not use. Ties are state changed inside the code under test.
- Opt-in: thirty-three held-out cases cannot show it is better.

### The job

**Job ledger.** A SQLite database in WAL mode that holds every run's budget, lease, attempts and events
([ADR 0012](decisions/0012-job-ledger.md)).

- Each action's worst case is reserved before it is dispatched, dispatch is recorded before anything starts, and each
  attempt settles once: committed at its actual cost, released if it never ran, or lost and charged in full.
- Leases carry fencing tokens, so a worker that lost its lease changes nothing. Events are append-only and numbered
  without gaps, and the database itself refuses overspending, rewriting history and reopening a closed run.
- A resumed worker reconciles what was in flight instead of repeating it, so a crash never buys another run; this is
  tested by killing worker processes mid-run and with a stateful property test.
- `ow search --ledger` runs a search as a ledger job: each replay is paid for before it starts and its receipt is kept
  beside the ledger, so the same search run again pays only for what is missing and labels the probes it reused. The
  witness and the verifier still run their fresh trials outside it.
- `ow cancel` records a request to cancel a run, which needs no lease: from then on the run reserves nothing, so its
  job stops before its next paid step and closes the run as cancelled, and a run no worker holds is closed at once
  ([ADR 0027](decisions/0027-cancelling-a-job.md)).
- `ow status` reads a ledger over a connection that may not change it, so it never creates, upgrades or writes one,
  and shows a run's lease, spending, attempts and events.
- `ow backup` copies the database with SQLite's online backup API, consistent while a job runs, then the receipts
  beside it, and checks that every committed receipt is there with its digest. `ow restore` never overwrites, checks
  every file against the backup's manifest, and cancels each run that could still spend, so a restored copy never pays
  again for steps the original may have taken after the backup
  ([ADR 0028](decisions/0028-ledger-backup-and-restore.md)).

**Tool interface.** What a model decision may say ([ADR 0013](decisions/0013-typed-tool-actions.md)): one strict,
tagged object per decision for the blueprint's four tools, a submission and a stop, with every cap enforced.

- Tests, spans, state and receipts are named only by handles issued for one job, so a node ID, a path or a literal
  environment key never validates, and sham and transfer cannot be asked for.
- A registry refuses malformed text, invented actions, bad arguments and unissued handles with typed codes before any
  handler runs, and caps output at 8 KiB. Seventeen hostile decisions are shown never to reach a handler.
- The probe and evidence handlers are real: a probe replays the named tests through the job ledger in a fresh guest,
  restoring one issued handle when asked, and returns only an observation in handles (the outcome, the tests that ran,
  the normalized failure, whether the restore changed anything), never output, messages, paths or values; evidence
  shows committed receipts again as a paid read.
- Scripted decisions run through every layer with each paid action in the ledger once, and replay without paying
  again.
- Submit is real too: it accepts a claim only on the job's own receipts (see the job loop).
- Locate and read answer from an in-memory index of the tree's Python definitions, parsed with `ast` and never
  imported, with their literal facts ([ADR 0029](decisions/0029-code-index.md)): locate matches a query and issues
  span handles, and read shows at most 100 numbered lines of an issued span after hashing its file again. Links,
  generated paths and secret-looking names are denied and a changed file is stale, all before anything is paid. Only
  policy 7 offers them to a model, while it chooses restores (see the job loop).

**Model boundary.** One contract for every model ([ADR 0014](decisions/0014-provider-boundary.md)): a provider is
pinned to one model and price, counts its prompt's tokens before the call, and reports the tokens used, the finish
reason, the request ID and the model that answered.

- Every call is one decision attempt in the job ledger, reserved at its worst case (the measured prompt, an output cap
  shrunk to what the run has left, and their price) and dispatched before the provider is called; one call never
  exceeds the blueprint's 8k profile.
- A rate limit or overload is retried at most twice inside the same reservation, within the deadline, and then
  recorded as an outage. Any other failure, or a reply that reports more than was reserved, is charged in full. A
  reply from another model is paid for and refused.
- A committed reply is never bought again: a resumed run is answered from the stored reply, including after a worker
  is killed mid-call.
- Every commit tests it against a scripted stand-in model.

**Local model.** A pinned model ([ADR 0015](decisions/0015-local-inference.md)): GGUF file by size and SHA-256,
llama.cpp build, chat template digest, 8k context, temperature 0 and seed, all in the model ID.

- `llama-server` runs only on checked weights, on a private UNIX socket with no TCP port, offline, fully on the GPU,
  with a cut environment, and is refused unless it reports the pinned build, template, context and weights. Tokens are
  counted by the server itself.
- Each call's schema is narrowed to the job's issued handles, so the grammar cannot put the victim in an order or
  invent a handle.
- `ow model-smoke` qualifies a model at this boundary: with the 1.5B on an 8 GB M1, 10/10 replies were accepted and
  identical on repeat, about 2 s for short prompts and 14 s near the input cap; the 7B also had 10/10 accepted, at
  about six times the latency ([results](../results/model-smoke/README.md)).

**Job loop.** `ow investigate` drives one incident as one ledger run ([ADR 0016](decisions/0016-job-loop.md),
[ADR 0017](decisions/0017-searching-policy.md)).

- The victim alone and the captured order are checked first; two disagreeing references close the job as inconclusive.
- The fixed policy then narrows the order to one polluter as ranked search does, one paid pair probe per subset; tests
  that fail the victim only together end the job as an interaction.
- On the witnessed pair it first replays the pair once more with the recorder observing which of the project's
  attributes changed before the victim; if the victim still failed as the target, each changed attribute, by name
  only, becomes a handle the polluter writes, after its environment keys
  ([ADR 0020](decisions/0020-observed-attribute-handles.md), policy 4; on the 32 development incidents it took the
  verified mechanisms from four to nine, [results](../results/job-loop-policy4/README.md)).
- It then restores the polluter's handles, a key the victim names first, then those sharing most words with the
  victim's name, and claims the first that rescues the victim ([ADR 0019](decisions/0019-restore-order.md)).
- When the polluter writes several and a pinned local model is given, the model chooses which to restore instead, from
  a bounded prompt of data (the witnessed pair, the static reading and every observation, never source, output or how
  long a replay took), under a schema that allows only restores of that pair on handles the polluter writes and no
  restore has tried, each with a prediction ([ADR 0022](decisions/0022-what-a-job-shows-its-model.md), policy 5).
- It offers a mechanism claim only for a handle whose restore has rescued the victim
  ([ADR 0024](decisions/0024-claim-only-what-was-rescued.md), policy 6).
- With `--reads-code` the model may also locate and read the job's code while it chooses, and only its prompt holds
  the newest read's lines ([ADR 0030](decisions/0030-a-model-that-reads-code.md), policy 7, opt-in).
- A claim is accepted only if it cites the job's own receipts of the pair failing and, for a mechanism, of the restore
  rescuing the victim. Otherwise the witnessed pair is frozen, never an untested mechanism.
- The job's identity includes the policy version, the model and the prompt digests, so the same job run again resumes,
  and `--replay` shows it from the ledger with no runner and no model.
- On thirteen development incidents the fixed policy made thirteen claims, three of them signed mechanisms; the 1.5B
  model lost one of those ([results](../results/job-loop-search/README.md)). Under policy 4, on the 8 of 32
  development incidents that reach a model, the 7B made the fixed policy's three verified mechanism claims and the
  1.5B none of them ([results](../results/job-loop-models/README.md)).

### Verifying and publishing

**Mechanism verifier.** Five arms with a fresh donor per transfer, an inert placebo for the sham, and checks that
every intervention was applied at the victim's boundary. Captured values stay in memory.

- Handles are environment variables (`env:NAME`) or, since [ADR 0011](decisions/0011-module-attribute-handles.md),
  module attributes holding plain JSON data (`attr:MODULE:QUALNAME`), restored in place.
- On real repositories, attribute mechanisms are supported and signed on eight: django-hug, and on held-out incidents
  declared in advance, terrascan's findings dict, pyMeterBus's debug flag and crom's factory setting; then, found by
  job policy 4 ([ADR 0020](decisions/0020-observed-attribute-handles.md)), chuda's default logger configuration and,
  on its held-out run, engfmt's `Spacer` and a policy dict in policyuniverse's tests; and a class's instance counter in
  ColonyScanalyser, a `src/` project.
- Two development cases are order witnesses; on the held-out sets, near-misses end as order witness only, and a
  registry of classes fails closed.

**Independent verifier.** `ow-verifier`, a separate program with its own Ed25519 key (mode 0600, never overwritten).
It re-checks the source tree, draws its own schedule seed, replays all five arms in the candidate's image and signs a
verdict that binds the candidate, the tree before and after, every trial and its own identity. `ow check` rejects
forged, edited and mismatched verdicts. A test enforces that the controller never imports the verifier's key or
signing code.

**Evidence bundles.** `ow export` packages a signed verdict with a deterministic Markdown report and a declarative
replay recipe. Loading proves every file against its digest and re-derives the report and recipe from the signed
verdict, so an edited report or doctored recipe is caught. `ow replay` repeats the arms offline with the verdict's own
seed and reports whether it reproduced; `ow review` keeps an append-only log of the owner's decisions.

**Check.** `ow publish-check` posts an accepted, approved finding to the commit its verdict names, as an
always-neutral check rendered from the signed bundle. The approval binds the check's digest and lasts at most 7 days;
the ledger records the publication before GitHub is asked, so a lost answer is found instead of posted twice
([ADR 0035](decisions/0035-advisory-check.md)). It is posted only while its commit is on a branch it was tested on, so
a force-push that dropped the commit stops it ([ADR 0043](decisions/0043-checks-follow-their-branch.md)).

### Operating and measuring

**Traces.** `--trace` on `ow investigate` and `ow-verifier verify` writes OpenTelemetry spans as OTLP JSON lines to a
local file: the job, each decision's context pack, model request and validation, each tool call and metered replay,
phase changes, and the verifier's trials. Attributes come from an allowlist of identifiers, digests, codes and
timings, and an exception is kept by its type alone. `ow traces` summarizes a file
([ADR 0038](decisions/0038-traces.md)).

**Report.** `ow report` reads a job ledger and its receipts without changing them and reports on the hours before now:
the runs and leases as they stand, then intake, runs, attempts and their charge, replays per image and decisions per
pinned model. Receipts are read for timing, completion, model and tokens only. It ends with what needs attention, and
its exit status says whether anything does ([ADR 0047](decisions/0047-operating-report.md)).

**Doctor.** `ow doctor` checks a machine before it runs jobs: the engine answers and applies seccomp, the guests'
seccomp profile is the one this build ships, and, given an image, a standard-library canary run under the replay flags
reports from inside the guest that its user, capabilities, seccomp mode, writable paths, network and limits are what
the runner sets. Given weights, they and the llama-server build must be the pin's
([ADR 0048](decisions/0048-doctor.md)).

**Paired analysis.** `ow compare` compares two arms on the same incidents from a table of outcomes, with seeds
averaged within an incident, a seeded bootstrap over repositories and a decision from the interval and a declared
margin ([ADR 0049](decisions/0049-paired-analysis.md)). It trusts each row's verdict; how rows are judged is the run's
own protocol.

## Layout

```text
src/orderwitness/
├── models/          strict schemas: failure signatures, verdicts, incidents
├── recorder/        in-guest pytest plugin and the controller-side event parser
├── sandbox/         local and container runners, receipts, the guests' seccomp profile, the canary, ow sweep, the disposable VM
├── probe/           classifier, polluter search, order witness, confirmation, mechanism arms
├── verifier/        the independent verifier: signing key, signed verdicts, ow-verifier
├── bundle/          evidence bundles: replay recipe, review report, offline replay, review log
├── ledger/          the job ledger: budgets, leases, attempts, resumption, cancel, backup, status, report, purge
├── tools/           what a model decision may say and do: typed actions, handles, registry, handlers
├── providers/       the model contract, the scripted stand-in, model pins and the llama.cpp adapter
├── prompts/         the agent's versioned prompt templates
├── controller/      the job loop: references, the fixed policy, the context pack, stop rules, claims
├── context/         read-only static facts: each test's shared-state writes, predecessor ranking, the code index
├── curation/        screening: sample, survey, incident drafts, ledger, negative controls, the locked set
├── intake/          GitHub intake: webhook, listener, pulled deliveries, fetch, capture, snapshot, admission, worker
├── publish/         the advisory check: rendered from a signed bundle, approved, then published
├── telemetry/       OpenTelemetry spans, the local JSON-lines exporter and the ow traces summary
├── inventory/       each guest image's package inventory and the advisory scan
├── evaluation/      the paired analysis behind ow compare
├── cli.py           the ow command
├── console.py       exit codes and input errors shared by ow and ow-verifier
├── doctor.py        ow doctor: whether this machine can run jobs, and what a guest gets inside the boundary
├── existing_tool.py detect-test-pollution, the paired comparison's existing tool
├── explorer.py      builds the evidence explorer from the committed results
├── model_smoke.py   ow model-smoke: a model's valid actions, repeatability and speed at the decision boundary
├── release.py       the release checks: tag, notes from the changelog, manifest
├── reproduce.py     make reproduce: fetch and check each upstream source, build its image, replay every bundle
└── tree.py          source-tree digests, identical to the recipes' shell pipeline
images/              generic guest Containerfile, the optional system-package layer under it, and the engine's default seccomp profile, verbatim
recipes/             reviewed, hash-locked environments for real projects
benchmark/public/    publishable incident manifests
examples/            a runnable incident for the bundled fixture project
site/                the evidence explorer's page
results/             measured results, with no third-party source
docs/                design decisions, case studies, operations guides, artwork
tests/               unit, integration, container, security and guest-compatibility suites
.github/             the ci, release, reproduce and site workflows, issue forms
```
