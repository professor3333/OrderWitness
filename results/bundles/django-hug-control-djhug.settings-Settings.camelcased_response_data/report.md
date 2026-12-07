# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-07T10:35:09Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/jounderwood/django-hug @ `778b16f568ce9fdb01f360b7bff89c9d8b6c2ef7` |
| Polluter | `tests/test_settings.py::test_camelcased_response_data_ok` |
| Victim | `tests/test_api.py::test_simple_post_ok` |
| State handle | `attr:djhug.settings:Settings.camelcased_response_data` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_api.py:56` |
| Candidate digest | `325b052b35339ffa30e90382686aa39e6a5e112cc32fbc2acdc1b9d10acb5fc6` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`attr:djhug.settings:Settings.camelcased_response_data`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1170035621). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 1 · restore: `target_fail` (expected `pass`)
- Trial 6 · transfer: `pass` (expected `target_fail`)
- Trial 7 · transfer: `pass` (expected `target_fail`)
- Trial 8 · restore: `target_fail` (expected `pass`)
- Trial 9 · transfer: `pass` (expected `target_fail`)
- Trial 12 · restore: `target_fail` (expected `pass`)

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
ow check --verdict django-hug-control-djhug.settings-Settings.camelcased_response_data/verdict.json \
  --candidate django-hug-control-djhug.settings-Settings.camelcased_response_data/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay django-hug-control-djhug.settings-Settings.camelcased_response_data/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review django-hug-control-djhug.settings-Settings.camelcased_response_data --decision accepted --reason "reproduced locally"
```
