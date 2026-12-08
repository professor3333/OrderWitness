# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T03:49:31Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/ganehag/pyMeterBus @ `bc853aa38ac6b10301bdf97f13ac25b36985316f` |
| Polluter | `tests/test_globals.py::TestSequenceFunctions::test_debug_set_true` |
| Victim | `tests/test_globals.py::TestSequenceFunctions::test_debug_default_value` |
| State handle | `attr:meterbus.globals:g._field_defaults` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_globals.py:19` |
| Candidate digest | `94fe0a10706cb77f7c07f414a179db00a4e616cebed56b64d7de6050ad7eb23f` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`attr:meterbus.globals:g._field_defaults`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 775044101). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `attr:ow_recorder:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 0 · restore: `target_fail` (expected `pass`)
- Trial 2 · transfer: `pass` (expected `target_fail`)
- Trial 4 · restore: `target_fail` (expected `pass`)
- Trial 9 · transfer: `pass` (expected `target_fail`)
- Trial 10 · restore: `target_fail` (expected `pass`)
- Trial 11 · transfer: `pass` (expected `target_fail`)

## Environment

- Source tree digest: `898b46b20ec29e8236d3a1486d40bfec5a6b0374343a7c691c61a731a53c5a71`
- Guest image: `sha256:594727fc4023f0137f4ea5614363314df842d896149dc49176105628cb671b52`
- Python 3.7, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict pyMeterBus-control-meterbus.globals-g._field_defaults/verdict.json \
  --candidate pyMeterBus-control-meterbus.globals-g._field_defaults/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay pyMeterBus-control-meterbus.globals-g._field_defaults/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review pyMeterBus-control-meterbus.globals-g._field_defaults --decision accepted --reason "reproduced locally"
```
