# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-28T05:44:31Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/Erik-White/ColonyScanalyser @ `38034b7d62a7c4f72a9f6981d0218c23f22cc7c8` |
| Polluter | `tests/unit/test_image_file.py::TestImageFile::TestProperties::test_image[timestamp_image2-False]` |
| Victim | `tests/unit/test_base.py::TestUnique::test_init` |
| State handle | `attr:colonyscanalyser.base:Unique._id` |
| Target failure | call phase · `builtins.AssertionError` · `tests/unit/test_base.py:182` |
| Candidate digest | `5135f8c001812cb022dd07f3cad747f50eafea0f1aa657492b87482583f42aac` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`attr:colonyscanalyser.base:Unique._id`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1047560363). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 0 · transfer: `pass` (expected `target_fail`)
- Trial 2 · restore: `target_fail` (expected `pass`)
- Trial 6 · restore: `target_fail` (expected `pass`)
- Trial 7 · restore: `target_fail` (expected `pass`)
- Trial 10 · transfer: `pass` (expected `target_fail`)
- Trial 11 · transfer: `pass` (expected `target_fail`)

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
ow check --verdict ColonyScanalyser-control-colonyscanalyser.base-Unique._id/verdict.json \
  --candidate ColonyScanalyser-control-colonyscanalyser.base-Unique._id/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay ColonyScanalyser-control-colonyscanalyser.base-Unique._id/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review ColonyScanalyser-control-colonyscanalyser.base-Unique._id --decision accepted --reason "reproduced locally"
```
