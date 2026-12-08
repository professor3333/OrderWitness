# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-08T03:49:10Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/ganehag/pyMeterBus @ `bc853aa38ac6b10301bdf97f13ac25b36985316f` |
| Polluter | `tests/test_globals.py::TestSequenceFunctions::test_debug_set_true` |
| Victim | `tests/test_globals.py::TestSequenceFunctions::test_debug_default_value` |
| State handle | `attr:meterbus.globals:g.debug` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_globals.py:19` |
| Candidate digest | `e0cb8cf9110cdbb166fbd4e5a67d409d6ce2f8fb9ef5f6a48e4e255ccd45622c` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`attr:meterbus.globals:g.debug`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 285624986). Every trial ran in a new container.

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
ow check --verdict pyMeterBus-claim-meterbus.globals-g.debug/verdict.json \
  --candidate pyMeterBus-claim-meterbus.globals-g.debug/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay pyMeterBus-claim-meterbus.globals-g.debug/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review pyMeterBus-claim-meterbus.globals-g.debug --decision accepted --reason "reproduced locally"
```
