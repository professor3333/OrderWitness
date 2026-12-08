# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T12:36:49Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/thegetty/crom @ `98bb6be4e32b4c81eb7e0b5e841a915b015abaf0` |
| Polluter | `tests/test_model.py::TestAutoIdentifiers::test_bad_autoid` |
| Victim | `tests/test_add_classification.py::TestAddClassification::test_add_classification` |
| State handle | `attr:cromulent.model:factory.auto_assign_id` |
| Target failure | call phase · `cromulent.model.ConfigurationError` · `cromulent/model.py:281` |
| Candidate digest | `b5edc25d0b14423ab32924d5cb4f4aaec99e52f1b18ac46f7e4b0bd30120cad8` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`attr:cromulent.model:factory.auto_assign_id`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1433834626). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 0 · transfer: `pass` (expected `target_fail`)
- Trial 1 · restore: `target_fail` (expected `pass`)
- Trial 5 · transfer: `pass` (expected `target_fail`)
- Trial 6 · restore: `target_fail` (expected `pass`)
- Trial 7 · restore: `target_fail` (expected `pass`)
- Trial 13 · transfer: `pass` (expected `target_fail`)

## Environment

- Source tree digest: `4bef2b13fe7c276a370e5f193336644c79dfd24f14b717524cfc4fdc0ef0a104`
- Guest image: `sha256:cc8c89e81dfe3dc3e7198bebf0b71077b7e1e7e2c052ff4e358e608d392daf0d`
- Python 3.8, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict crom-control-cromulent.model-factory.auto_assign_id/verdict.json \
  --candidate crom-control-cromulent.model-factory.auto_assign_id/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay crom-control-cromulent.model-factory.auto_assign_id/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review crom-control-cromulent.model-factory.auto_assign_id --decision accepted --reason "reproduced locally"
```
