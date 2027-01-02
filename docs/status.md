# Project status in detail

What is built, measured and still open, item by item, each with the record behind it. The README's
[status](../README.md#project-status) summarizes it, and the [changelog](../CHANGELOG.md) records each change as it
lands.

## What is built

- [x] In-guest recorder: actual order, phases and normalized failure signatures, from Python 3.6 to 3.12 and pytest
  3.5 to 9
- [x] Locked-down container runner, with every boundary probed from inside the guest
- [x] Polluter search: order-preserving delta debugging, and opt-in ranked search from a static reading
- [x] Projects that keep their package under `src/`: a recorded run names the directories it imported from, and replays
  use them ([ADR 0050](decisions/0050-source-roots.md))
- [x] Projects that look up their own installed version: a recorded run names their packages, and replays show them as
  installed ([ADR 0054](decisions/0054-the-projects-own-metadata.md))
- [x] Projects whose tests run system programs such as `git`: a recipe locks the Debian packages for its image
  ([ADR 0055](decisions/0055-system-packages-in-guest-images.md))
- [x] Five-arm mechanism verification, for environment variables and module attributes holding plain data
- [x] Independent signing verifier, and offline-replayable evidence bundles with a review log
- [x] Pre-registered screening of the iPFlakies dataset: 154 repositories screened, 71 reproduced, every outcome
  recorded
- [x] Job ledger: worst-case reservations, fenced leases, crash recovery that never pays twice, and cancellation
- [x] Typed tool actions, a provider contract, and two pinned local models (Qwen2.5-Coder 1.5B and 7B) behind a
  grammar
- [x] Job loop (`ow investigate`): references, search, observed attributes and restores, with claims only on the job's
  own receipts
- [x] Clean-machine reproduction of every published bundle on GitHub-hosted runners, 21 published runs, and weekly
- [x] Versioned releases with a manifest and an evidence archive, a changelog and a citation file
- [x] An [evidence explorer](https://professor3333.github.io/OrderWitness/) that lists every published record, with
  each verdict's signature checked when it is built
- [x] Held-out run of job policy 4 on five fresh incidents
  ([#71](https://github.com/professor3333/OrderWitness/issues/71)): two mechanisms verified
- [x] The 7B model in the job loop ([#75](https://github.com/professor3333/OrderWitness/issues/75)): as good as the
  fixed policy on the incidents it was asked about, and no better
- [x] Job policy 5: no replay times in a model's prompt, and only the polluter's own handles on offer
  ([results](../results/job-loop-policy5/README.md))
- [x] Job policy 6: a mechanism claim on offer only after a rescue. This is the version frozen for the paired
  comparison ([results](../results/job-loop-policy6/README.md))
- [x] The plain search the comparison needs: the same 11 mechanisms as the fixed policy on 37 development incidents, with
  326 replays against 283 ([results](../results/job-loop-plain/README.md))
- [x] The comparison's other arms: two model arms, a one-shot answer and a general agent, whose prompts are not frozen
  yet ([#127](https://github.com/professor3333/OrderWitness/issues/127)), and an existing tool, detect-test-pollution.
  On the 25 development incidents it could run on, it named the fixed policy's polluter every time
  ([results](../results/existing-tool-dev/README.md))
- [x] A [locked evaluation set](../benchmark/locked/README.md): 24 incidents no policy has seen, and 12 negative controls
- [ ] The paired comparison on that set, against deterministic baselines and an existing tool (milestone 5,
  [#122](https://github.com/professor3333/OrderWitness/issues/122)). flakehound needs Python 3.10 or newer, and every
  incident in the set runs on 3.6 to 3.8, so it cannot be that tool
- [x] A code index for `locate` and `read`:
  - the index and both tools exist ([ADR 0029](decisions/0029-code-index.md)), and found the writer for 5 of 11
    verified handles against 3 for a text search ([results](../results/code-index/README.md));
  - policy 7 offers them to a model choosing restores (`ow investigate --reads-code`,
    [ADR 0030](decisions/0030-a-model-that-reads-code.md)). With the 1.5B it did not help: no verified mechanism, as
    without the tools ([results](../results/job-loop-policy7/README.md)). The 7B is still to be measured
- [x] VM-level isolation: `ow vm-run` gives a command a sealed, disposable VM with a rootless engine
  ([ADR 0056](decisions/0056-a-disposable-vm-for-each-run.md), [guide](operations/disposable-vm.md)). It is optional
- [ ] The verifier under its own OS account: left out, by decision
  ([ADR 0057](decisions/0057-the-verifier-shares-the-developers-account.md))
- [x] Backup and restore of a job ledger and its receipts ([ADR 0028](decisions/0028-ledger-backup-and-restore.md))
- [x] GitHub check and webhook intake (milestone 6):
  - deliveries are verified, allowlisted and stored with their answer (`ow intake`,
    [ADR 0031](decisions/0031-webhook-intake.md)) and received by a loopback listener (`ow serve`,
    [ADR 0032](decisions/0032-webhook-listener.md));
  - a project's own recorded CI run becomes an incident with `ow capture`
    ([ADR 0033](decisions/0033-captured-incidents.md)), and `ow fetch` downloads a recorded delivery's stream as a
    GitHub App and captures it ([ADR 0034](decisions/0034-fetching-a-recorded-stream.md));
  - an accepted finding is posted to its commit as an advisory, neutral check, once and only with the owner's approval
    (`ow approve-check`, `ow publish-check`, [ADR 0035](decisions/0035-advisory-check.md));
  - `ow snapshot` keeps the source of each captured commit, read-only under its tree digest
    ([ADR 0036](decisions/0036-commit-snapshots.md)), and `ow investigate --delivery` runs the delivery as a job on
    the image the owner approved for the repository, refusing one the commit's dependencies no longer fit
    ([ADR 0037](decisions/0037-jobs-from-deliveries.md)). A container test runs that whole path, from a recorded red
    run to a mechanism claim, against GitHub stand-ins;
  - `--trace` writes a job's and a verification's OpenTelemetry spans to a local file, holding identifiers, digests,
    codes and timings but nothing of the project ([ADR 0038](decisions/0038-traces.md));
  - a rollback to the previous release was rehearsed and timed ([ADR 0039](decisions/0039-rolling-back-a-release.md));
  - `ow work` runs fetch, snapshot and each admitted delivery's job as deliveries arrive, one worker per ledger
    ([ADR 0040](decisions/0040-delivery-worker.md));
  - the whole path was shown on a repository the owner controls: a failed CI run became a verified mechanism and a
    neutral check on its commit ([results](../results/github-app-demonstration/README.md));
  - `ow pull` takes deliveries from the App's own delivery log instead, so nothing has to listen: a red run on the
    same repository reached a mechanism claim in one `ow work --pull-secret-file` pass of 20 s, with the webhook
    pointing at an address that never answers ([ADR 0042](decisions/0042-pulling-deliveries.md),
    [results](../results/pull-intake/README.md));
  - a check is posted only while its commit is on a branch it was tested on: after a real force-push dropped an
    approved finding's commit, nothing was posted, and the same approval posted the check once the commit was back
    ([ADR 0043](decisions/0043-checks-follow-their-branch.md), [results](../results/force-push/README.md)).

## Milestones

The milestones follow the blueprint's eight, from validation to release.

### ✅ 0 · Validate

*Reproduce real pairs in full-repository environments.*

- Reproduction gate met on two repositories, both with a supported mechanism.
- Maintainer interviews not done.

### ✅ 1 · Vertical slice

*Record, replay and verify one environment-variable mechanism end to end.*

- Mechanisms signed on 14 repositories. The pre-registered screening reproduced nine of them. Three more ran only
  after a limit was lifted: [source roots](../results/source-roots/README.md),
  [an old pytest](../results/old-pytest/README.md) and [a missing compiler](../results/system-compilers/README.md).
- The job loop runs incidents end to end.
- The verifier is a separate program with its own key. An OS account of its own was left out
  ([ADR 0057](decisions/0057-the-verifier-shares-the-developers-account.md)).

### ✅ 2 · Runtime and retrieval

*Durable job ledger, budgets, crash recovery, code index.*

- Ledger, typed tool actions, provider contract and metered handlers done (ADRs [0012](decisions/0012-job-ledger.md),
  [0013](decisions/0013-typed-tool-actions.md), [0014](decisions/0014-provider-boundary.md)).
- Code index and its two tools built and measured on development incidents ([ADR 0029](decisions/0029-code-index.md)), and
  offered to a model by the opt-in policy 7, measured with the 1.5B: no verified mechanism
  ([ADR 0030](decisions/0030-a-model-that-reads-code.md)).

### 🚧 3 · Diagnostic intelligence

*Ranked search baseline, hypothesis-driven probes.*

- Ranked search with recorded hypotheses.
- Attribute handles ([ADR 0011](decisions/0011-module-attribute-handles.md)).
- Jobs observe changed attributes and reached all four signed attribute mechanisms on their own, plus a fifth
  ([ADR 0020](decisions/0020-observed-attribute-handles.md), development cases).

### ✅ 4 · Reliability and security

*Isolation, offline execution, redaction, signed manifests.*

- Container isolation and signed verdicts done.
- A hostile project run end to end, every forbidden request refused ([ADR 0041](decisions/0041-hostile-fixtures.md)).
- Bounded guest writes.
- Every recipe image inventoried and scanned ([ADR 0045](decisions/0045-guest-image-inventory-and-scan.md)).
- A seccomp profile narrowed from the engine default ([ADR 0046](decisions/0046-guest-seccomp-profile.md)).
- An optional disposable VM with a rootless engine around each command
  ([ADR 0056](decisions/0056-a-disposable-vm-for-each-run.md)).

### 🚧 5 · Controlled evaluation

*Paired comparison against strong deterministic baselines.*

- Declared held-out runs of the fixed policy.
- The evaluation set is locked ([ADR 0023](decisions/0023-locked-evaluation-set.md)).
- The paired comparison's analysis is built and tried on development runs
  ([ADR 0049](decisions/0049-paired-analysis.md)).
- The comparison itself is not started.

### ✅ 6 · Production integration

*GitHub check, webhook intake, backup and restore.*

- Ledger backup and restore ([ADR 0028](decisions/0028-ledger-backup-and-restore.md)) and `ow status` done.
- Webhook deliveries received, verified and stored (ADRs [0031](decisions/0031-webhook-intake.md),
  [0032](decisions/0032-webhook-listener.md)).
- Incidents captured from a project's own CI run ([ADR 0033](decisions/0033-captured-incidents.md)) and fetched for a
  recorded delivery ([ADR 0034](decisions/0034-fetching-a-recorded-stream.md)).
- Approved findings posted as advisory checks ([ADR 0035](decisions/0035-advisory-check.md)).
- Captured commits snapshotted ([ADR 0036](decisions/0036-commit-snapshots.md)) and run as jobs on an approved image
  ([ADR 0037](decisions/0037-jobs-from-deliveries.md)).
- Jobs and verifications traced ([ADR 0038](decisions/0038-traces.md)).
- A rollback to 0.5.0 rehearsed ([ADR 0039](decisions/0039-rolling-back-a-release.md)).
- A worker taking deliveries to their jobs ([ADR 0040](decisions/0040-delivery-worker.md)).
- Demonstrated end to end on an owned repository ([results](../results/github-app-demonstration/README.md)).

### 🚧 7 · Release

*Clean-machine reproduction, documentation, demo.*

- Clean-machine reproduction of every bundle.
- Versioned releases from v0.1.0 ([ADR 0018](decisions/0018-versions-and-releases.md)).
- A recorded demo of a real run opens the README.
