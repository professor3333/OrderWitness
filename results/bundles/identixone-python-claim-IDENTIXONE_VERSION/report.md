# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-05T03:10:06Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/identixone/identixone-python @ `232e5dfcf98ebe91a3ed433a265be161ee965a5e` |
| Polluter | `tests/api/test_api_client.py::TestAPIClient::test_version_get_from_environ` |
| Victim | `tests/api/test_api_client.py::TestAPIClient::test_unsupported_version_raises_exception` |
| State handle | `env:IDENTIXONE_VERSION` |
| Target failure | call phase · `builtins.AssertionError` · `tests/api/test_api_client.py:17` |
| Candidate digest | `ec1283ff74c5b890cfeb8203f73ea44fab67d9e6e3ca635104d2544ae72e1580` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`env:IDENTIXONE_VERSION`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 856075591). Every trial ran in a new container.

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
ow check --verdict identixone-python-claim-IDENTIXONE_VERSION/verdict.json \
  --candidate identixone-python-claim-IDENTIXONE_VERSION/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay identixone-python-claim-IDENTIXONE_VERSION/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review identixone-python-claim-IDENTIXONE_VERSION --decision accepted --reason "reproduced locally"
```
