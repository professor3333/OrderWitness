# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-28T05:43:50Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/Erik-White/ColonyScanalyser @ `38034b7d62a7c4f72a9f6981d0218c23f22cc7c8` |
| Polluter | `tests/unit/test_image_file.py::TestImageFile::TestProperties::test_image[timestamp_image2-False]` |
| Victim | `tests/unit/test_base.py::TestUnique::test_init` |
| State handle | `attr:colonyscanalyser.base:Unique.id_count` |
| Target failure | call phase · `builtins.AssertionError` · `tests/unit/test_base.py:182` |
| Candidate digest | `4955d7dbad14698cebf45db2d031f845a00f5a0d2a2ef29c8266000264a99494` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`attr:colonyscanalyser.base:Unique.id_count`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 2093585889). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 3/3 |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 3/3 |

### Observations that disagree with the claim

None: every trial gave its arm's expected result.

## Environment

- Source tree digest: `c7b83fe04113591e53b240af39f140b30fa482aacf4ffafd14b36259a451b513`
- Guest image: `sha256:c44bf69a3e58defb81710db561346cd9100cd9bc368b3e567f323eb262094ea2`
- Python 3.8, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.13.0, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count/verdict.json \
  --candidate ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count --decision accepted --reason "reproduced locally"
```
