# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-12T03:24:30Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/mehdisadeghi/clashogram @ `5b8cc18adfc92ad381040ee25b750df462122939` |
| Polluter | `test_everything.py::MessageFactoryTestCase::test_format_time_fa` |
| Victim | `test_everything.py::MessageFactoryTestCase::test_format_time_default` |
| State handle | `env:LANG` |
| Target failure | call phase · `builtins.AssertionError` · `test_everything.py:221` |
| Candidate digest | `0b58baac3ec76d179d8601235fbc30f3d3bdc8d6fefd6a0e483f864892cb50e4` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`env:LANG`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 938972176). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 3/3 |
| sham | polluter, restore the untouched placebo `env:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 3/3 |

### Observations that disagree with the claim

None: every trial gave its arm's expected result.

## Environment

- Source tree digest: `9605b232ab6591b2b594b5c3a01c4ce80742e827275744bd75ea64781d8e47f4`
- Guest image: `sha256:2a466576dac939d105528949a74a664b3b45f658100a242b87dbd22433aae524`
- Python 3.6, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict clashogram-claim-LANG/verdict.json \
  --candidate clashogram-claim-LANG/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay clashogram-claim-LANG/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review clashogram-claim-LANG --decision accepted --reason "reproduced locally"
```
