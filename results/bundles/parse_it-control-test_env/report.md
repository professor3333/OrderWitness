# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-05T03:09:54Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/naorlivne/parse_it @ `886d7de0e74e67edc136411a5220e35c1149e743` |
| Polluter | `test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case` |
| Victim | `test/test_prase_it.py::BaseTests::test_envvar_defined_false` |
| State handle | `env:test_env` |
| Target failure | call phase · `builtins.AssertionError` · `test/test_prase_it.py:766` |
| Candidate digest | `b717986c25eb25cdf8406684e466fcfc1b289c5cfb71986a72bc943a10b8faf6` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`env:test_env`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 1912046641). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `env:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 2 · transfer: `pass` (expected `target_fail`)
- Trial 8 · transfer: `pass` (expected `target_fail`)
- Trial 9 · transfer: `pass` (expected `target_fail`)
- Trial 10 · restore: `target_fail` (expected `pass`)
- Trial 11 · restore: `target_fail` (expected `pass`)
- Trial 14 · restore: `target_fail` (expected `pass`)

## Environment

- Source tree digest: `1197c93e6f7e2842a2db89000e6f412caaafe9853b1a0ea07c3098d6ea122dec`
- Guest image: `sha256:0f5c06d14c311647289998b0c1a12fcfb7f4cbba110aca0a82637406bbe88d47`
- Python 3.8, pytest 6.2.5, hash seed `0`
- Disabled plugins: none
- Test environment variables set: `TEST_FILES_LOCATION`
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict parse_it-control-test_env/verdict.json \
  --candidate parse_it-control-test_env/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay parse_it-control-test_env/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review parse_it-control-test_env --decision accepted --reason "reproduced locally"
```
