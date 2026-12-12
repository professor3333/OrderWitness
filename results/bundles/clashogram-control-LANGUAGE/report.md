# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-12T03:25:23Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/mehdisadeghi/clashogram @ `5b8cc18adfc92ad381040ee25b750df462122939` |
| Polluter | `test_everything.py::MessageFactoryTestCase::test_format_time_fa` |
| Victim | `test_everything.py::MessageFactoryTestCase::test_format_time_default` |
| State handle | `env:LANGUAGE` |
| Target failure | call phase · `builtins.AssertionError` · `test_everything.py:221` |
| Candidate digest | `404e3ca0681ed1a2537363cf41410e9a487d70dfadb6799fb2c0cf6e41789c46` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`env:LANGUAGE`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 305069623). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `env:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 2 · transfer: `pass` (expected `target_fail`)
- Trial 4 · restore: `target_fail` (expected `pass`)
- Trial 6 · transfer: `pass` (expected `target_fail`)
- Trial 7 · restore: `target_fail` (expected `pass`)
- Trial 8 · restore: `target_fail` (expected `pass`)
- Trial 12 · transfer: `pass` (expected `target_fail`)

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
ow check --verdict clashogram-control-LANGUAGE/verdict.json \
  --candidate clashogram-control-LANGUAGE/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay clashogram-control-LANGUAGE/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review clashogram-control-LANGUAGE --decision accepted --reason "reproduced locally"
```
