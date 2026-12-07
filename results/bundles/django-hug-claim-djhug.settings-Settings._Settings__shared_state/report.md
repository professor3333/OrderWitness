# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-07T10:34:51Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/jounderwood/django-hug @ `778b16f568ce9fdb01f360b7bff89c9d8b6c2ef7` |
| Polluter | `tests/test_settings.py::test_camelcased_response_data_ok` |
| Victim | `tests/test_api.py::test_simple_post_ok` |
| State handle | `attr:djhug.settings:Settings._Settings__shared_state` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_api.py:56` |
| Candidate digest | `a6e6bd72e96f7508af1c0c61d37019471106d742812d14481892228c429884f2` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`attr:djhug.settings:Settings._Settings__shared_state`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 395744240). Every trial ran in a new container.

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

- Source tree digest: `1964bbbdc3c9a668ce7bb288a9db83af2a461d488dc9aa6d542fe675ebd3401a`
- Guest image: `sha256:ddef50e8da0758111281a66e911a910c72c0159cac6352ed225c8d4c46631856`
- Python 3.7, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict django-hug-claim-djhug.settings-Settings._Settings__shared_state/verdict.json \
  --candidate django-hug-claim-djhug.settings-Settings._Settings__shared_state/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay django-hug-claim-djhug.settings-Settings._Settings__shared_state/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review django-hug-claim-djhug.settings-Settings._Settings__shared_state --decision accepted --reason "reproduced locally"
```
