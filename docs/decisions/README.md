# Design decisions

Each decision record says what was decided, why, what else was considered and what follows from it. Records are
dated. A later change is added to a record as a dated amendment, or made in a new record that names the one it
builds on; the original decision is never rewritten.

**Areas:** [Evidence and verification](#evidence-and-verification) · [Isolation and security](#isolation-and-security) · [Search and the job loop](#search-and-the-job-loop) · [Evaluation and data](#evaluation-and-data) · [GitHub integration](#github-integration) · [Releases and operations](#releases-and-operations)

## Evidence and verification

What a claim must survive, and who may accept it.

| ADR | Decision | Date |
|:--|:--|:--|
| [0001](0001-dependency-free-in-guest-recorder.md) | The in-guest recorder is a dependency-free pytest plugin that runs under old project interpreters | 2026-12-01 |
| [0003](0003-five-arm-mechanism-verification.md) | A mechanism verdict rests on five controlled arms: alone, pair, restore, sham and transfer | 2026-12-02 |
| [0005](0005-independent-signing-verifier.md) | An independent verifier, with its own key, replays every claim and signs the verdict | 2026-12-05 |
| [0006](0006-evidence-bundles.md) | Evidence bundles derive everything from the signed verdict and replay offline | 2026-12-05 |
| [0011](0011-module-attribute-handles.md) | Module-attribute state handles with JSON values, restored in place | 2026-12-07 |
| [0020](0020-observed-attribute-handles.md) | Observe which project attributes the polluter changed, by name only, and issue them to jobs as policy 4 | 2026-12-15 |
| [0057](0057-the-verifier-shares-the-developers-account.md) | The verifier shares the developer's operating-system account: what separates it today, and what that does not stop | 2027-01-02 |

## Isolation and security

How other people's test code is contained, and how that is checked.

| ADR | Decision | Date |
|:--|:--|:--|
| [0002](0002-container-isolation-for-replays.md) | Replays run in locked-down disposable containers, with the boundary verified from inside, and the known gaps recorded | 2026-12-01 |
| [0009](0009-scratch-copy-workspace.md) | Tests can run in a writable scratch copy while the source stays read-only | 2026-12-06 |
| [0050](0050-source-roots.md) | An incident names the project directories its run imported from, such as `src`, as the recorder saw them, and every replay puts them on the import path | 2026-12-28 |
| [0051](0051-command-line-tests-see.md) | Recording removes the recorder's own options from `sys.argv`, and a captured incident's replays show tests a bare command line; earlier incidents replay as before | 2026-12-28 |
| [0052](0052-pytest-before-rootdir.md) | Under a pytest older than 3.5, the recorder adds `--rootdir` itself, with 3.5's meaning, so projects with such a pin can run | 2026-12-29 |
| [0053](0053-one-form-of-node-id.md) | The recorder reports `Class::method` under every pytest, never the older `Class::()::method`, and matches orders the same way | 2026-12-29 |
| [0054](0054-the-projects-own-metadata.md) | An incident names the project's own installed packages by name and version, as the recorder saw them, and every replay shows them as installed, without entry points | 2026-12-29 |
| [0055](0055-system-packages-in-guest-images.md) | A recipe can lock Debian packages by archive and SHA-256, installed in a layer under its unchanged guest image | 2026-12-29 |
| [0041](0041-hostile-fixtures.md) | A synthetic hostile project runs end to end in `tests/security`: a scripted model obeys its injected instructions, every forbidden request is refused, no canary reaches anything shown or published, and the verifier refuses the decoy | 2026-12-23 |
| [0044](0044-guest-output-expires.md) | What a guest printed is kept beside its receipt, outside the digest the ledger commits, so `ow purge` can remove it once its replay settled a week ago (by the ledger's clock) and the job still replays; backups leave it out | 2026-12-23 |
| [0045](0045-guest-image-inventory-and-scan.md) | Every recipe image has a CycloneDX inventory read from inside it, tied to its recipe's pins; a dated OSV scan informs an image's approval and never blocks it | 2026-12-23 |
| [0046](0046-guest-seccomp-profile.md) | Guests run under the engine's default seccomp profile less fourteen syscalls (process inspection, native AIO and four others), derived in code from the pinned upstream file | 2026-12-23 |
| [0048](0048-doctor.md) | `ow doctor` checks the engine, the shipped seccomp profile, a pinned model and, from inside an image, the replay boundary a guest gets, before a machine runs jobs | 2026-12-23 |
| [0056](0056-a-disposable-vm-for-each-run.md) | `ow vm-run` gives a command a fresh clone of a pinned VM as its container engine: rootless, sealed from the network and from `sudo` before project code runs, powered off at a limit, and deleted afterwards | 2027-01-02 |

## Search and the job loop

How a job finds the polluter and chooses each paid step, and what a model may do.

| ADR | Decision | Date |
|:--|:--|:--|
| [0004](0004-order-preserving-polluter-search.md) | Polluter search is order-preserving delta debugging with a replay budget | 2026-12-04 |
| [0007](0007-ranked-polluter-search.md) | Ranked search tests static suspects first, and stays opt-in until evaluated | 2026-12-05 |
| [0012](0012-job-ledger.md) | A SQLite job ledger with worst-case reservations and fenced leases | 2026-12-12 |
| [0013](0013-typed-tool-actions.md) | Typed tool actions, issued handles and a registry that refuses before dispatch | 2026-12-12 |
| [0014](0014-provider-boundary.md) | One provider contract, and every model call paid for through the ledger | 2026-12-13 |
| [0015](0015-local-inference.md) | A pinned local model, served on a private socket, held to a grammar per job | 2026-12-13 |
| [0016](0016-job-loop.md) | One job, one ledger run: references, a fixed fast path, then one paid decision at a time | 2026-12-14 |
| [0017](0017-searching-policy.md) | The fixed policy searches for the polluter first; a model only chooses which written key to restore | 2026-12-14 |
| [0019](0019-restore-order.md) | Job policy 3: restore the keys the victim names or shares words with first; refuse PASS and PWD names | 2026-12-15 |
| [0022](0022-what-a-job-shows-its-model.md) | Job policy 5: show a model no replay times, and offer it only the handles its polluter writes | 2026-12-19 |
| [0024](0024-claim-only-what-was-rescued.md) | Job policy 6: offer a model a mechanism claim only for a handle whose restore rescued the victim | 2026-12-19 |
| [0027](0027-cancelling-a-job.md) | Cancel a job by a request in the ledger: its next step is refused, and its run closes as cancelled | 2026-12-22 |
| [0028](0028-ledger-backup-and-restore.md) | Back up a ledger with SQLite's backup API and its receipts; a restore cancels every run that could still spend | 2026-12-22 |
| [0029](0029-code-index.md) | Index a tree's Python definitions and their literal facts with `ast`, for `locate` and `read` | 2026-12-22 |
| [0030](0030-a-model-that-reads-code.md) | Job policy 7, opt-in: a model choosing restores may also locate and read the tree's code | 2026-12-22 |
| [0047](0047-operating-report.md) | `ow report` reads a job ledger and its receipts without changing them and says what needs attention: a lost attempt, a missing or changed receipt, a lease that ended with work in flight, a rise in failing replays, a check with no answer | 2026-12-23 |

## Evaluation and data

How incidents are screened, held out and compared.

| ADR | Decision | Date |
|:--|:--|:--|
| [0008](0008-pre-registered-screening.md) | Dataset candidates are screened in a pre-registered order, and every outcome is recorded | 2026-12-06 |
| [0010](0010-hosted-reproduction-runner.md) | A GitHub-hosted runner reproduces the published evidence, by hand and weekly | 2026-12-07 |
| [0021](0021-evidence-explorer.md) | A static evidence explorer on GitHub Pages, built from the committed results, with every signature checked | 2026-12-15 |
| [0023](0023-locked-evaluation-set.md) | The locked evaluation set: 24 unread incidents and 12 negative controls, chosen by a rule written before any control is run | 2026-12-19 |
| [0025](0025-comparison-arms.md) | The arms of the paired comparison: what each one gets, and what it may use | 2026-12-20 |
| [0049](0049-paired-analysis.md) | The paired comparison's analysis is code fixed before the locked run: incidents as units with seeds averaged, a seeded bootstrap over repositories, a decision from the interval and a declared margin, and cost per success undefined at zero | 2026-12-23 |

## GitHub integration

From a project's red CI run to an advisory check on its commit.

| ADR | Decision | Date |
|:--|:--|:--|
| [0031](0031-webhook-intake.md) | Webhook intake: check size and signature before parsing, then store every signed delivery with its answer | 2026-12-22 |
| [0032](0032-webhook-listener.md) | The webhook listener binds a loopback address only and serves one bounded request at a time | 2026-12-22 |
| [0033](0033-captured-incidents.md) | A recorded CI run gives at most one incident: its first failure, with every test before it, and nothing relaxed to keep one | 2026-12-22 |
| [0034](0034-fetching-a-recorded-stream.md) | Fetch a recorded run's stream with a token for one repository and Actions read, checked against the delivery, bounded, and never followed with credentials | 2026-12-22 |
| [0035](0035-advisory-check.md) | A check is always neutral, rendered from a signed bundle, approved by its digest for at most 7 days, and posted once | 2026-12-22 |
| [0036](0036-commit-snapshots.md) | A captured commit's source comes from its archive, checked to be that commit, bounded, unpacked with every entry checked first, and kept read-only under its tree digest | 2026-12-22 |
| [0037](0037-jobs-from-deliveries.md) | A captured delivery runs as a job against its commit's snapshot on the image the owner approved for its repository by content ID, refused if the commit changed a dependency file the image was built from | 2026-12-22 |
| [0040](0040-delivery-worker.md) | `ow work` takes recorded deliveries through fetch, snapshot and their fixed-policy job in one pass, or one pass every N seconds, through the commands' own code; one worker per ledger, never publishing or asking a model | 2026-12-22 |
| [0042](0042-pulling-deliveries.md) | `ow pull` reads the App's own delivery log with its JWT and gives each new delivery to the listener's intake function, once its compactly re-serialized payload matches the logged signature; `ow work --pull-secret-file` pulls each pass, so nothing listens on the network | 2026-12-23 |
| [0043](0043-checks-follow-their-branch.md) | A check is posted only while GitHub shows its commit on a branch it was tested on (its recorded runs' branches, or one the owner names), so a force-push that dropped the commit stops it; a deleted branch counts only through the default branch | 2026-12-23 |

## Releases and operations

Versions, traces and rolling back.

| ADR | Decision | Date |
|:--|:--|:--|
| [0018](0018-versions-and-releases.md) | Semantic versions, tags on main, releases published from a tag by a checked workflow | 2026-12-14 |
| [0038](0038-traces.md) | `--trace` writes a job's and a verification's OpenTelemetry spans as OTLP JSON lines to a local file, through the command's own tracer provider, with allowlisted attributes holding identifiers, digests, codes and timings only, and exceptions kept by type alone | 2026-12-22 |
| [0039](0039-rolling-back-a-release.md) | A rollback reinstalls the previous release from its checked assets; ledgers only move forward, so an older release refuses a newer schema without writing and the newer ledger is kept for rolling forward; the rehearsal against 0.5.0 is declared, timed and published | 2026-12-22 |
