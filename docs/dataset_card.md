# Dataset card: the OrderWitness benchmark incidents

The incidents OrderWitness is developed and evaluated on: order-dependent pytest failures in real repositories,
pinned to exact revisions, each confirmed by replaying it in fresh containers. The manifests are in
[`benchmark/public/`](../benchmark/public/README.md). The recipes that build their environments are in
[`recipes/`](../recipes/).

## Contents

[ACTUAL RESULT, 2026-12-21] **76 incidents from 74 repositories.**

| Split | Incidents | What they have been used for |
|:--|:--:|:--|
| Public demo | 4 (parse_it, and three from identixone-python) | screened by hand for milestone 0; case studies |
| Development | 28 from the screening sample | building ranked search, attribute handles and job policies 1 to 4 |
| Held out, now seen | 5 (engfmt, sporco, PyJsonFriendly, l293d, policyuniverse) | held out until policy 4's held-out run ([results](../results/job-loop-policy4-heldout/README.md)); development cases for any later policy |
| [Locked evaluation set](../benchmark/locked/README.md) | 24 (impedance.py, jupyter-sigplot, compilertools, python-httpproblem, pythondi, PySyncDroid, devtracker, colltools, py_ev, py-vkontakte, plai, jackfruit, base10, qgrid, docker-pretty-ps, filestack-python, nodal, Tale, QTAF, flask-smorest, plcx, HARK, schematics_to_swagger, wellpathpy) | screening only, never read for their state; no policy runs on them before a declaration is pushed |
| Held out | 1 (Verifone) | screening only, but its two tests were read during it, so it is not in the locked set |
| Held out, after the lock | 14 (elemental, pytidy, mdutils, pytm, OccamTools, Flask-JWT-Router, freezegun, saga, ReactOBus, pyradigm, observed, cloudnetpy, dynamic-conf, zanna) | screening only; screened after the locked set was fixed, so not in it, and not read for their state |

**12 negative controls** complete the locked set, from 12 more repositories: four whose reported order passes, four
whose victim fails with no test before it, and four whose failure is reported in the wrong phase
([ADR 0023](decisions/0023-locked-evaluation-set.md), [how they were chosen](../results/locked-set/README.md)). They
are in [`benchmark/locked/controls/`](../benchmark/locked/controls/), and are not counted above.

Each incident is one JSON manifest, which validates against `orderwitness.models.IncidentManifest`. It records:
- the repository URL and revision;
- the guest image's digest, and the runner configuration;
- the order of tests to replay, as pytest node IDs, ending with the victim;
- the victim's target signature: phase, exception type and the innermost failing line inside the project;
- its provenance and contamination grade.

**There is no project source in a manifest or a recipe, and no label.** A manifest does not name the polluter or the
shared state. The labels of the locked set are in [`v1.json`](../benchmark/locked/v1.json), which no job is given.
The dataset's polluters are kept with the screening records and used only to grade results.

## Sources

- **iPFlakies** by Wang, Chen and Lam, `ipflakies_dataset`
  ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)), licensed CC BY 4.0. The screening reads
  `Minimized.csv`, checked by MD5 (`a296824cde2407393867140f2ddb9f2b`) before use. The CSVs are not committed.
- **IDoFT** is planned for discovering new cases only, and has not been used.
- **Each upstream repository** keeps its own license. Every recipe's `source.json` names the license at the pinned
  revision, and [ATTRIBUTION.md](../ATTRIBUTION.md) lists them all. One, plai, declares no license at its
  revision, which is recorded as `NONE`.

## How the incidents were made

**Sampling** ([ADR 0008](decisions/0008-pre-registered-screening.md),
[`results/screening/`](../results/screening/)):
1. Filter `Minimized.csv`: `Detected == True`, `OD_Type == victim`, and a recorded polluter. That leaves 12,441 of
   17,536 rows: 563 distinct victims in 158 repositories.
2. Exclude three repositories, with reasons recorded:
   - parse_it and identixone-python were screened by hand before sampling;
   - the rows under one URL and revision belong to several unrelated projects, so they can't be attributed.
3. Group the rest by repository, and shuffle the groups with seed `20261206`. The result is an order of 155
   repositories.
4. Screen them in that order, none skipped, under the rules fixed before the first screening. Each outcome is
   recorded with a reason. Positions 0 to 139 are done; position 86 repeats position 52's repository and revision, so
   it is recorded as a duplicate and not counted.

**Screening one repository:**
1. Fetch the source at the dataset's revision, and lock its dependencies to what existed when the dataset was
   published.
2. Build an offline guest image on the project's own Python.
3. Try the first three recorded victims in sorted order, each with up to three of its recorded polluters, until one
   pair reproduces.
4. A pair counts as reproduced only when its drafted incident passes `ow confirm` in fresh containers: the victim
   passes alone, and the reconstructed order fails with the target signature, in every trial.

**Making the incident** (`orderwitness.curation`):
- Every order is **reconstructed**, and none is a recorded CI order. Other tests are sampled from the real collection,
  and the polluter is put at a random position, with a recorded seed. The victim goes last.
- A sampled test that does not pass in the replayed order is dropped and the order redrawn. Other recorded victims of
  the same project are left out by hand only for the hand-screened incidents. The drafter does not exclude them, so 12
  of the 72 incidents from the screening sample hold at least one, which passes in its place in that order.
- The order qualifies only after a clean replay of the whole order fails with the target signature (`ow confirm`).
- Projects whose tests write into their own tree get a writable scratch copy of the source. The original stays
  read-only ([ADR 0009](decisions/0009-scratch-copy-workspace.md)).

**Yield:** 71 of the 154 screened repositories reproduced. One more incident comes from a secondary pair: in
scikit-hep, the first victim fails alone, but another recorded pair reproduced. The 83 that did not reproduce are
recorded with their reasons:
- 24 did not confirm;
- 14 declare only an unsupported Python;
- 11 gave only invalid runs, in 10 of them because the recorded polluter fails even alone;
- 15 had a collection failure, and 5 a build failure;
- 9 had source that is no longer available;
- 3 had a victim that fails alone;
- 2 had a pair that was not collected.

The [evaluation page](evaluation.md#reproducing-recorded-pairs) breaks this down by batch.

**What each image holds** ([ADR 0045](decisions/0045-guest-image-inventory-and-scan.md)): every recipe carries
`inventory.cdx.json`, a CycloneDX list of the Python distributions and Debian packages in its image, read from inside
it. It shows the locked packages and also what the pinned base image brought: its `pip`, `setuptools` and `wheel`, and
its operating system (Debian 11 for the 19 Python 3.6 images, Debian 12 for the 66 Python 3.7 and 3.8 images, and
Debian 13 for the one Python 3.9 image). The [first scan](../results/image-scan/README.md) against OSV found
advisories in every image. The images are kept as they are, because their old pins are part of what is reproduced.

## Contamination

**Every incident is graded HIGH.** Each pair, its revision and often its fix are public and predate the models that
might be used. These incidents show what the system does in its environment, not what a model can infer about unseen
code. A blind evaluation needs new incidents recorded after the models' training, with their labels sealed outside
the repository. None exist yet.

## Known biases

- **Era and language.** The projects are from the iPFlakies era (around 2020 to 2022): legacy Pythons from 3.6 and
  old pytest versions, from 3.5.
- **Buildable and deterministic only.** Screening keeps projects that still build offline and fail the same way every
  time. Projects that need native compilers, external services or timing are under-represented.
- **Mechanisms.** Of the 29 incidents read for their state, 3 are driven purely by environment variables. The rest
  share state through module and class attributes, registries, caches, logging and `sys.modules`. Only environment
  variables and attributes holding plain data can be tested as mechanisms.
- **Several polluters.** A victim can have several recorded polluters. Search results are compared against the whole
  set.
- **Small numbers.** 76 incidents from 74 repositories cannot support precise rates. Every page that reports a rate
  gives its denominator.

## License

The manifests, recipes and screening records are derived from the iPFlakies dataset. Following its CC BY 4.0
license, they carry this notice: *derived from ipflakies_dataset by Wang, Chen and Lam
(doi:10.5281/zenodo.6176417), licensed CC BY 4.0. Modified: filtered, sampled by a seeded order, with reconstructed
orders and target signatures measured here.* Everything else in the repository is under its
[Apache-2.0 license](../LICENSE). Third-party source is never redistributed.
