# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-05T03:10:17Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/identixone/identixone-python @ `232e5dfcf98ebe91a3ed433a265be161ee965a5e` |
| Polluter | `tests/api/test_api_client.py::TestAPIClient::test_version_get_from_environ` |
| Victim | `tests/api/test_api_client.py::TestAPIClient::test_unsupported_version_raises_exception` |
| State handle | `env:VERSION` |
| Target failure | call phase · `builtins.AssertionError` · `tests/api/test_api_client.py:17` |
| Candidate digest | `c5ff0a88b7a24572bf920d32cdb5fcbaceb204c9fa6400d7149e877c1416790d` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`env:VERSION`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1560503790). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `env:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 0 · transfer: `pass` (expected `target_fail`)
- Trial 2 · transfer: `pass` (expected `target_fail`)
- Trial 4 · restore: `target_fail` (expected `pass`)
- Trial 6 · transfer: `pass` (expected `target_fail`)
- Trial 13 · restore: `target_fail` (expected `pass`)
- Trial 14 · restore: `target_fail` (expected `pass`)

## Environment

- Source tree digest: `d61c75cd877c22c23e78750ff7a4d11e0ea237bea149038f38b35f765201a7c1`
- Guest image: `sha256:f36367039bbf29ccba88c7d60c0f5e6cecd5f83b6035c398d487a8b3d1194b52`
- Python 3.6, pytest 5.2.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict identixone-python-control-VERSION/verdict.json \
  --candidate identixone-python-control-VERSION/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay identixone-python-control-VERSION/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review identixone-python-control-VERSION --decision accepted --reason "reproduced locally"
```
