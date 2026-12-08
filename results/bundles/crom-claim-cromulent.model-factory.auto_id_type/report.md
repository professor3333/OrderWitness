# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T12:36:25Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/thegetty/crom @ `98bb6be4e32b4c81eb7e0b5e841a915b015abaf0` |
| Polluter | `tests/test_model.py::TestAutoIdentifiers::test_bad_autoid` |
| Victim | `tests/test_add_classification.py::TestAddClassification::test_add_classification` |
| State handle | `attr:cromulent.model:factory.auto_id_type` |
| Target failure | call phase · `cromulent.model.ConfigurationError` · `cromulent/model.py:281` |
| Candidate digest | `6a70356d75c9273173fca2ca4b31a8d2dd9eafabd93e35fb679ce9d7db91efff` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`attr:cromulent.model:factory.auto_id_type`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1977069801). Every trial ran in a new container.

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
ow check --verdict crom-claim-cromulent.model-factory.auto_id_type/verdict.json \
  --candidate crom-claim-cromulent.model-factory.auto_id_type/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay crom-claim-cromulent.model-factory.auto_id_type/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review crom-claim-cromulent.model-factory.auto_id_type --decision accepted --reason "reproduced locally"
```
