# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T03:48:15Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/cesar-rodriguez/terrascan @ `fd4ca9d23e694185fd5cb9ddf357b52b15adc6ca` |
| Polluter | `tests/test_terrascan.py::test_fail` |
| Victim | `tests/test_terrascan.py::test_success` |
| State handle | `attr:terrascan.terrascan:jsonOutput` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_terrascan.py:26` |
| Candidate digest | `96ca6fdef4d7bccb59a21c24af4f0b853cfd2edafda12db01dc68895e5a81fcf` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`attr:terrascan.terrascan:jsonOutput`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 638671896). Every trial ran in a new container.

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

- Source tree digest: `bb83548f7f389f07cb34b694cbfe21cf0d529773b6c78c753078a7945a945c39`
- Guest image: `sha256:82aa9503482bf60fb2d2ad5c9c4691c38ca075db564b5dd88273a24265792961`
- Python 3.8, pytest 6.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict terrascan-claim-terrascan.terrascan-jsonOutput/verdict.json \
  --candidate terrascan-claim-terrascan.terrascan-jsonOutput/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay terrascan-claim-terrascan.terrascan-jsonOutput/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review terrascan-claim-terrascan.terrascan-jsonOutput --decision accepted --reason "reproduced locally"
```
