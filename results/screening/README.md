# Screening the iPFlakies dataset: first pre-registered batch

[ACTUAL RESULT, 2026-12-06] The first ten repositories of the pre-registered screening order, screened in order with
none skipped, under the protocol in [ADR 0008](../../docs/decisions/0008-pre-registered-screening.md) and its dated
amendments.

## Primary result

**2 of 10 screened repositories reproduced at least one recorded pair.** A pair counts only when its drafted incident
passed `ow confirm`: the victim passed alone, and the reconstructed order failed with the target signature, in every
fresh trial.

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

The full reasons, environments, image IDs and every pair's outcome are in [`records.jsonl`](records.jsonl). Each
attempt's dependency input and hash-locked resolution are in [`attempts/`](attempts/).

## What the failures say

| Cause | Repositories | Could change with |
|:--|:--:|:--|
| Upstream gone | 1 | nothing: the source is lost |
| Runner and recorder limits | 3 | a writable scratch copy of the source (#1, now built, see below), recorder support for Python 3.5 (#3), dropping `--rootdir` for old pytest (#5) |
| Out of scope by design | 1 | nothing: external services need a different evidence contract (#2) |
| Reconstructed order | 3 | choosing unrelated tests that neither fail nor clean; the drafter now drops tests that fail (applied from #7) |
| Reproduced | 2 | |

**Secondary observation, defined after screening:** in 5 of the 10 repositories, a recorded pair reproduced in
isolation: the victim passed alone and failed right after the polluter. Three of those five did not survive as
incidents, because a random reconstructed order brought in tests that fail or clean the state. Whether a pair
reproduces is not the same question as whether an incident built around it reproduces.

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

None of them was used to develop ranked search, so they are its held-out cases.

## Limits

- **Ten repositories is a rough first estimate.** Two of ten is consistent with a wide range of true rates. The
  ledger continues in the same order.
- **Rules, not tuning.** Environments follow fixed rules. A repository might reproduce under a hand-tuned environment
  or another seed, and the records say exactly what was tried.
- **Builds ran on arm64,** with one amd64 build under emulation (#1).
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
- [`confirmations/`](confirmations/): `ow confirm` reports for the two benchmark incidents.

```bash
uv run ow-curate summary --sample results/screening/sample.json --ledger results/screening/records.jsonl
```
