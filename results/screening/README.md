# Screening the iPFlakies dataset: pre-registered batches

[ACTUAL RESULT, 2026-12-06 and 2026-12-07] The first twenty repositories of the pre-registered screening order,
screened in order with none skipped, in two batches of ten, under the protocol in
[ADR 0008](../../docs/decisions/0008-pre-registered-screening.md) and its dated amendments.

## Primary result

**8 of 20 screened repositories reproduced at least one recorded pair.** A pair counts only when its drafted incident
passed `ow confirm`: the victim passed alone, and the reconstructed order failed with the target signature, in every
fresh trial.

| Positions | Screened | Reproduced |
|:--|--:|--:|
| 0–9 (2026-12-06) | 10 | 2 |
| 10–19 (2026-12-07), with scratch copies | 10 | 6 |
| **All** | **20** | **8** |

The second batch ran under the scratch-copy amendment, adopted after the first batch and before the second began.
The batches differ in their repositories too, so the difference between 2 and 6 does not measure the amendment, and
whether any of the second batch's six needed a scratch copy was not tested.

### First batch, positions 0–9

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 0 | `surycat/tukio` | source unavailable | the repository no longer exists on GitHub |
| 1 | `scikit-hep/scikit-hep` | victim fails alone | it writes a file into the working directory, which is the read-only project mount (built for amd64: two dependencies have no arm64 wheels) |
| 2 | `wilfredinni/coo` | victim fails alone | it needs the live Twitter API; guests are offline |
| 3 | `tjdevries/easy_python_requirements` | unsupported Python | declares only Python 3.4 and 3.5; the recorder needs 3.6 or newer |
| 4 | `WCraaS/wcraas_common` | **reproduced** | environment variables; confirmed 3/3 and 3/3 |
| 5 | `mtik00/yamicache` | collection failed | its pinned pytest 3.2.1 rejects the runner's `--rootdir` option |
| 6 | `runwayml/model-sdk` | not confirmed | the pair reproduced, but a sampled unrelated test fails even alone, so no trial of the order was clean |
| 7 | `hypoport/python-aws-dataclasses` | not confirmed | the pair reproduced, but four sampled tests between polluter and victim each clean the state |
| 8 | `Cornices/cornice.ext.swagger` | **reproduced** | shared state inside the library, not the environment; confirmed 3/3 and 3/3 |
| 9 | `Gsllchb/DotDot` | not confirmed | every pair reproduces alone, but all four tests pollute each other, so no order has a clean polluter |

### Second batch, positions 10–19

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 10 | `omersaraf/IOCynergy` | not confirmed | all three pairs reproduce, but 6 of the 11 sampled tests between polluter and victim each rescue the victim; five of them reinitialize the library's global container |
| 11 | `aitgon/wopmars` | not confirmed | the pair reproduces (the polluter leaves an output file the victim checks for), but one of the four sampled tests between them rescues the victim |
| 12 | `daknuett/ljson` | **reproduced** | two of three pairs confirmed; the third pair's order contains a test that rescues it |
| 13 | `Osirium/vcdriver` | **reproduced** | built for amd64: `cffi` 1.11.5 has no arm64 wheel |
| 14 | `weka-io/easypy` | **reproduced** | all three victims confirmed |
| 15 | `kade-robertson/config-better` | **reproduced** | all three victims confirmed |
| 16 | `Varkal/chuda` | **reproduced** | with the project's own pins, including pytest 5.0.1 |
| 17 | `jounderwood/django-hug` | **reproduced** | both victims confirmed |
| 18 | `isnok/data-pypes` | unsupported Python | declares only Python 2.7, 3.4 and 3.5 |
| 19 | `MiCHiLU/fanstatic-tools` | unsupported Python | declares only Python 2.6, 2.7, 3.2 and 3.3 |

The full reasons, environments, image IDs and every pair's outcome are in [`records.jsonl`](records.jsonl). Each
attempt's dependency input and hash-locked resolution are in [`attempts/`](attempts/).

## What the failures say

| Cause | Repositories | Could change with |
|:--|:--:|:--|
| Upstream gone | 1 | nothing: the source is lost (#0) |
| Runner and recorder limits | 5 | a writable scratch copy of the source (#1, now built, see below); recorder support for Python 3.5 and older (#3, #18, #19); dropping `--rootdir` for old pytest (#5) |
| Out of scope by design | 1 | nothing: external services need a different evidence contract (#2) |
| Reconstructed order | 5 | choosing unrelated tests that neither fail nor clean the state (#6, #7, #9, #10, #11); the drafter drops tests that fail from #7 on, but a test that cleans the state still breaks the order |
| Reproduced | 8 | |

**Secondary observation, defined after the first batch:** a recorded pair reproduced in isolation (the victim passed
alone and failed right after the polluter) in 5 of the first ten repositories and 8 of the second ten. Five of those
13 did not survive as incidents, because a random reconstructed order brought in tests that fail or clean the state.
Whether a pair reproduces is not the same question as whether an incident built around it reproduces.

### What state the incidents share

Read from the source of each polluter and victim, **not yet tested by the mechanism check**:

| Incident | Shared state |
|:--|:--|
| `wcraas_common` | environment variables |
| `cornice.ext.swagger` | state inside the library |
| `ljson` | a dict in the tests' data module: the polluter's shallow copy marks a column unique in the shared original |
| `vcdriver` | a module-level config dict, which the polluter fills from `vcdriver_*` environment variables |
| `easypy` | `sys.modules`: the polluter's fixture removes every `easypy` module, so later imports create new classes (the project's CI runs that test file separately) |
| `config-better` | environment variables: `XDG_DATA_HOME`, `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`, one read by each victim |
| `chuda` | the process-wide logging registry: a `--verbose` run configures a named logger |
| `django-hug` | a class-level shared-state dict that keeps a setting after `override_settings` ends |

The mechanism check supports single environment keys today, which fit two of the eight directly. The blueprint's
next adapter covers plain module scalars; most of the state above is dicts, registries and module objects, which
neither adapter covers.

### Secondary analysis after the scratch copy, 2026-12-06

ADR 0009 added the writable scratch copy that position 1 lacked. Re-drafted with `--scratch-copy`, scikit-hep's pair
**confirms**: victim alone pass 3/3, reconstructed order target failure 3/3 at
`tests/dataset/test_numpydataset.py:46`, on linux/amd64. Under the amended runner, the first ten repositories would
give **3 of 10**.

This is a post-hoc analysis. The primary, pre-registered yield stays **2 of 10**, and the ledger keeps position 1's
recorded outcome. From position 10 on, the protocol uses scratch copies (ADR 0008, dated amendment).

## Incidents

The reproduced repositories became benchmark incidents, each re-confirmed with the image rebuilt from its published
recipe ([`confirmations/`](confirmations/)):

| Incident | Recipe | Target |
|:--|:--|:--|
| [`wcraas_common-env.json`](../../benchmark/public/wcraas_common-env.json) | [`recipes/wcraas_common`](../../recipes/wcraas_common/) | `AssertionError` at `tests/test_wcraas_common.py:20` |
| [`cornice.ext.swagger-spec.json`](../../benchmark/public/cornice.ext.swagger-spec.json) | [`recipes/cornice.ext.swagger`](../../recipes/cornice.ext.swagger/) | `CorniceSwaggerException` at `cornice_swagger/swagger.py:511` |
| [`scikit-hep-numpydataset.json`](../../benchmark/public/scikit-hep-numpydataset.json) (secondary, scratch copy) | [`recipes/scikit-hep`](../../recipes/scikit-hep/) | `AssertionError` at `tests/dataset/test_numpydataset.py:46` |
| [`ljson-delete.json`](../../benchmark/public/ljson-delete.json) | [`recipes/ljson`](../../recipes/ljson/) | `ValueError` at `ljson/base/disk.py:112` |
| [`vcdriver-config.json`](../../benchmark/public/vcdriver-config.json) | [`recipes/vcdriver`](../../recipes/vcdriver/) | `AssertionError` at `test/unit/test_config.py:100` |
| [`easypy-multiexception.json`](../../benchmark/public/easypy-multiexception.json) | [`recipes/easypy`](../../recipes/easypy/) | `_queue.Empty` at `tests/test_concurrency.py:170` |
| [`config-better-xdg-cache.json`](../../benchmark/public/config-better-xdg-cache.json) | [`recipes/config-better`](../../recipes/config-better/) | `AssertionError` at `tests/test___init__.py:124` |
| [`chuda-verbose.json`](../../benchmark/public/chuda-verbose.json) | [`recipes/chuda`](../../recipes/chuda/) | `AssertionError` at `tests/test_app.py:35` |
| [`django-hug-camelcase.json`](../../benchmark/public/django-hug-camelcase.json) | [`recipes/django-hug`](../../recipes/django-hug/) | `AssertionError` at `tests/test_api.py:56` |

Each reproduced repository contributes one incident, its first confirmed pair, so a repository with several victims
does not count several times. The ledger records every pair's outcome. None of these incidents was used to develop
ranked search, so they are its held-out cases.

**Two re-confirmations needed a retry.** On the images rebuilt from the published recipes, the first attempt for
`vcdriver-config` and `django-hug-camelcase` each had trials that hit the 15-second replay limit (15 to 19 seconds,
right after six image builds). Those trials are invalid evidence, not a different outcome. One clean retry confirmed
both, with every run between 2 and 6 seconds. The timed-out attempts are published in
[`confirmations/timed-out/`](confirmations/timed-out/).

## Limits

- **Twenty repositories is a rough estimate.** Eight of twenty is consistent with a wide range of true rates. The
  ledger continues in the same order.
- **Rules, not tuning.** Environments follow fixed rules. A repository might reproduce under a hand-tuned environment
  or another seed, and the records say exactly what was tried.
- **Builds ran on arm64,** with two amd64 builds under emulation (#1, #13).
- **Image IDs** in the ledger are those of the original screening builds. The published locks had local path
  comments rewritten to `requirements.in`, which changes no requirement but does change an image's ID, so the
  reproduced repositories' images were rebuilt from their recipes and re-confirmed.
- **Contamination:** these are public historical pairs, graded HIGH.

## Files

- [`sample.json`](sample.json): the pre-registered order, with the filter, counts, seed, exclusions and the
  CC BY 4.0 attribution and modification notice for the iPFlakies data (Wang, Chen and Lam,
  [doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)).
- [`records.jsonl`](records.jsonl): one record per screened repository, in sample order.
- [`attempts/`](attempts/): `requirements.in` and the hash-locked `requirements.txt` for every repository that
  reached a build.
- [`confirmations/`](confirmations/): `ow confirm` reports for the benchmark incidents, on images rebuilt from the
  published recipes; [`timed-out/`](confirmations/timed-out/) keeps the two first attempts that hit the replay limit.

```bash
uv run ow-curate summary --sample results/screening/sample.json --ledger results/screening/records.jsonl
```
