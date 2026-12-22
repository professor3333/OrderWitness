# OrderWitness evidence report

**Verdict: mechanism supported.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-22T14:05:39Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/professor3333/orderwitness-demo @ `9eb3dc466571a13c1328070bd1a600e7e49c4d8c` |
| Polluter | `tests/test_cli.py::test_the_cli_honours_the_loud_style` |
| Victim | `tests/test_config.py::test_the_default_style_is_plain` |
| State handle | `env:DEMO_GREETING_STYLE` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test_config.py:5` |
| Candidate digest | `683e72f6b3d31b4b1dd0e973f54e9fd8de9eb473ca2a3ff1593950a1f7c36b0e` |

## What this means

The victim passes alone and fails after the polluter. Restoring **`env:DEMO_GREETING_STYLE`** before the victim rescued it in every trial, a sham restore of an untouched key did not, and transferring only that value into a clean victim reproduced the failure. The handle is sufficient to explain this failure. Other shared state may be sufficient too. This supports triage; it is not a guarantee about any fix.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 47937338). Every trial ran in a new container.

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

- Source tree digest: `4ab71b5ac2a888413b04df6b6944f3c432d689c954c5e62f84abc924ef836ad3`
- Guest image: `sha256:a500c38687f8a7be152d7a82f61690574a7dac92d54a5050fae8dc2de26009f3`
- Python 3.12.16, pytest 9.2.0, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.6.0, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict orderwitness-demo-claim-DEMO_GREETING_STYLE/verdict.json \
  --candidate orderwitness-demo-claim-DEMO_GREETING_STYLE/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay orderwitness-demo-claim-DEMO_GREETING_STYLE/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review orderwitness-demo-claim-DEMO_GREETING_STYLE --decision accepted --reason "reproduced locally"
```
