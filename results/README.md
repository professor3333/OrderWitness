# Published results

Every number in the [README](../README.md) comes from a record in this directory. Each folder's own README says what
was measured, on which commit and incidents, and how; a run declared before it started links its declaration.

The [evidence explorer](https://professor3333.github.io/OrderWitness/) lists the same records with search and
filters, and checks each verdict's signature when it is built.

**Contents:** [Start here](#start-here) · [Reproducing incidents](#reproducing-incidents) ·
[Finding the polluter](#finding-the-polluter) · [Testing the mechanism](#testing-the-mechanism) ·
[The job loop](#the-job-loop) · [The comparison](#the-comparison) · [Running it](#running-it) ·
[Security](#security)

## Start here

| Folder | What it holds |
|:--|:--|
| [`signed/`](signed/README.md) | Nine mechanism claims chosen by a curator, each beside a near-miss control, every one replayed and signed by the independent verifier, with its public key |
| [`separate-verifier/`](separate-verifier/README.md) | The same 18 claims, declared and ready for a verifier under its own account; not run, and not planned here |
| [`bundles/`](bundles/README.md) | Each of those 18 verdicts packaged for a maintainer, with a report and a recipe, and replayed offline |
| [`reproduction/`](reproduction/README.md) | Every bundle reproduced on fresh GitHub-hosted runners: one record per published run, after a first rehearsal on the development machine |
| [`screening/`](screening/README.md) | The pre-registered screening of the iPFlakies dataset: 71 of 154 repositories reproduced, every outcome recorded |

## Reproducing incidents

| Folder | What it holds |
|:--|:--|
| [`screening/`](screening/README.md) | Each screened repository's outcome and reason, its locks, and each incident's confirmation on the image rebuilt from its recipe |
| [`milestone-0/`](milestone-0/) | parse_it and identixone-python collected, confirmed and witnessed in their full repositories ([parse_it](../docs/case-studies/parse_it.md), [identixone-python](../docs/case-studies/identixone-python.md)) |
| [`locked-set/`](locked-set/README.md) | How the locked evaluation set's 12 negative controls were found, every candidate included |

## Finding the polluter

| Folder | What it holds |
|:--|:--|
| [`search/`](search/) | Order-preserving delta debugging on the first four incidents |
| [`search-ranked/`](search-ranked/README.md) | Ranked search from a static reading on the same four, against delta debugging |
| [`search-heldout/`](search-heldout/README.md) | Ranked search on incidents it had not seen, batch by batch, against delta debugging |

## Testing the mechanism

| Folder | What it holds |
|:--|:--|
| [`milestone-1/`](milestone-1/) | The first five-arm checks of an environment variable, on parse_it and identixone-python, each beside a control |
| [`attribute-handles/`](attribute-handles/README.md) | Five-arm checks of module attributes holding plain data, on screened incidents |
| [`attribute-observation/`](attribute-observation/stage-1/README.md) | The recorder naming the attributes a polluter changed, on 32 pairs, against plain runs |
| [`case-studies/`](case-studies/README.md) | Verdicts signed to illustrate the case studies, such as wcraas_common's partial verdict |
| [`source-roots/`](source-roots/README.md) | A `src/` project that could not collect in screening, confirmed and signed once incidents could name source roots |
| [`old-pytest/`](old-pytest/README.md) | Six projects whose pytest predates `--rootdir`, tried again once the recorder could add it: three confirmed, one mechanism signed |
| [`old-node-ids/`](old-node-ids/README.md) | Three projects whose pytest names tests `Class::()::method`, tried again once the recorder used one form: one confirmed |
| [`own-metadata/`](own-metadata/README.md) | Two projects that look up their own installed version, tried again once replays could show it: both confirmed |
| [`system-packages/`](system-packages/README.md) | A project whose tests run `git`, tried again once its image could hold it: confirmed |
| [`system-compilers/`](system-compilers/README.md) | Four projects whose dependencies need a compiler, tried again once their images could hold one: three confirmed, one mechanism signed |

## The job loop

`ow investigate` runs an incident as one job, from its references to a frozen claim. Each policy version was run on
development incidents, and some on held-out ones declared before the run.

| Folder | What it holds |
|:--|:--|
| [`job-loop/`](job-loop/README.md) | Policy 1 on 13 development incidents, with the fixed policy and the 1.5B |
| [`job-loop-search/`](job-loop-search/README.md) | Policy 2, which searches before it explains: a claim on all 13 |
| [`job-loop-policy3/`](job-loop-policy3/README.md) | Policy 3 against its predicted outcomes, on the same 13 |
| [`job-loop-heldout/`](job-loop-heldout/README.md) | Policy 3 on 19 held-out incidents |
| [`job-loop-policy4/`](job-loop-policy4/README.md) | Policy 4, which observes changed attributes, on 32 development incidents |
| [`job-loop-policy4-heldout/`](job-loop-policy4-heldout/README.md) | Policy 4 on five held-out incidents |
| [`job-loop-models/`](job-loop-models/README.md) | The 1.5B and the 7B choosing restores under policy 4, against the fixed policy |
| [`job-loop-policy5/`](job-loop-policy5/README.md) | Policy 5: no replay times in a prompt, only the polluter's handles on offer |
| [`job-loop-policy6/`](job-loop-policy6/README.md) | Policy 6, frozen for the paired comparison: a mechanism claim only after a rescue |
| [`job-loop-policy7/`](job-loop-policy7/README.md) | Policy 7: the 1.5B with `locate` and `read` |
| [`model-smoke/`](model-smoke/README.md) | The pinned local models at the decision boundary, with their speed and memory |
| [`code-index/`](code-index/README.md) | The code index's writer recall, against a plain text search |

## The comparison

| Folder | What it holds |
|:--|:--|
| [`job-loop-plain/`](job-loop-plain/README.md) | The plain search against the fixed policy, on 37 development incidents |
| [`existing-tool-dev/`](existing-tool-dev/README.md) | detect-test-pollution, the comparison's existing tool, on the same incidents |
| [`paired-analysis/`](paired-analysis/README.md) | The paired analysis the locked comparison will use, tried on development runs |

## Running it

| Folder | What it holds |
|:--|:--|
| [`github-app-demonstration/`](github-app-demonstration/README.md) | A failed CI run on an owned repository taken to a verified mechanism and a neutral check |
| [`pull-intake/`](pull-intake/README.md) | The same, with deliveries pulled from the App's own log and nothing listening |
| [`force-push/`](force-push/README.md) | A check withheld while a force-push left its commit on no branch, and posted once it was back |
| [`cancellation/`](cancellation/README.md) | Cancelling a job with its worker running, and after its worker was killed |
| [`ledger-backup/`](ledger-backup/README.md) | Backing up and restoring real ledgers, and replaying their jobs from the copies |
| [`rollback/`](rollback/README.md) | A rollback to the previous release, rehearsed and timed |
| [`operating-report/`](operating-report/README.md) | The daily operating report on four development ledgers |

## Security

| Folder | What it holds |
|:--|:--|
| [`guest-seccomp/`](guest-seccomp/README.md) | Every incident confirmed and every bundle replayed under the guests' narrowed seccomp profile |
| [`disposable-vm/`](disposable-vm/README.md) | The published claims and the container tests inside the disposable VM of `ow vm-run`, against the published verdicts |
| [`image-scan/`](image-scan/README.md) | Scans of every recipe image's inventory against the OSV database |
