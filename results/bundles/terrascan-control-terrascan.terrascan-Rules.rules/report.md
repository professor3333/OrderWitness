# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T03:48:38Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/cesar-rodriguez/terrascan @ `fd4ca9d23e694185fd5cb9ddf357b52b15adc6ca` |
| Polluter | `tests/test_terrascan.py::test_fail` |
| Victim | `tests/test_terrascan.py::test_success` |
| State handle | `attr:terrascan.terrascan:Rules.rules` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_terrascan.py:26` |
| Candidate digest | `77809a63e12394a756cbaf0a073dd0f1e2d4fbee925ccc9d3d11f371bb22e4b0` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`attr:terrascan.terrascan:Rules.rules`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1255326286). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 0 · transfer: `pass` (expected `target_fail`)
- Trial 3 · transfer: `pass` (expected `target_fail`)
- Trial 6 · restore: `target_fail` (expected `pass`)
- Trial 10 · transfer: `pass` (expected `target_fail`)
- Trial 11 · restore: `target_fail` (expected `pass`)
- Trial 13 · restore: `target_fail` (expected `pass`)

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
ow check --verdict terrascan-control-terrascan.terrascan-Rules.rules/verdict.json \
  --candidate terrascan-control-terrascan.terrascan-Rules.rules/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay terrascan-control-terrascan.terrascan-Rules.rules/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review terrascan-control-terrascan.terrascan-Rules.rules --decision accepted --reason "reproduced locally"
```
