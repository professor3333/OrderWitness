# OrderWitness evidence report

**Verdict: order witness only.** Signed by the independent verifier, key `4f921ebf728ca770`, at 2026-12-07T04:48:28Z.

## Claim

| | |
|:--|:--|
| Repository | https://github.com/kade-robertson/config-better @ `c14638da3fe95a669a04db2602e1f6ea15591c36` |
| Polluter | `tests/test___init__.py::TestXDG::test_xdg_cache` |
| Victim | `tests/test___init__.py::TestLinuxNoXDG::test_noxdg_cache` |
| State handle | `env:XDG_CONFIG_HOME` |
| Target failure | call phase · `builtins.AssertionError` · `tests/test___init__.py:124` |
| Candidate digest | `d7a896d177777bda8e2fcf4aba5633e02a0add8b2efcdc2996b1058d25610d9b` |

## What this means

The victim passes alone and fails after the polluter, so the pair is a reproducible order witness. The mechanism arms did not all hold for **`env:XDG_CONFIG_HOME`**, so that handle does not explain the failure and **the cause is left empty**. The polluter may change other state, or need more than one channel.

## Evidence

Five arms, 3 fresh trials each, run in a schedule the verifier chose (seed 785471611). Every trial ran in a new container.

| Arm | What runs | Expected | Observed |
|:--|:--|:--|:--|
| alone | victim alone | `pass` | 3/3 |
| pair | polluter, then victim | `target_fail` | 3/3 |
| restore | polluter, restore the handle before the victim | `pass` | 0/3 (other: target_fail) |
| sham | polluter, restore the untouched placebo `env:OW_SHAM_PLACEBO` before the victim | `target_fail` | 3/3 |
| transfer | fresh donor polluter captures the handle; a clean victim gets only that value | `target_fail` | 0/3 (other: pass) |

### Observations that disagree with the claim

- Trial 1 · transfer: `pass` (expected `target_fail`)
- Trial 3 · restore: `target_fail` (expected `pass`)
- Trial 4 · transfer: `pass` (expected `target_fail`)
- Trial 5 · restore: `target_fail` (expected `pass`)
- Trial 9 · transfer: `pass` (expected `target_fail`)
- Trial 12 · restore: `target_fail` (expected `pass`)

## Environment

- Source tree digest: `0dff75be20fe56f5db04e69a727afbcf6d8c8370b909100057c4e8390c1b0a65`
- Guest image: `sha256:1970e804752311ed071152e57f55675a4758f281436b3840f2341c8d1b771286`
- Python 3.8, pytest 7.0.1, hash seed `0`
- Disabled plugins: none
- Test environment variables set: none
- Verifier: orderwitness 0.0.1, uid 501
- Captured state values are never recorded; reports note only whether a value changed.

## Check, replay and review

```bash
# Prove the verdict is authentic, using a public key you trust:
ow check --verdict config-better-control-XDG_CONFIG_HOME/verdict.json \
  --candidate config-better-control-XDG_CONFIG_HOME/candidate.json --public-key verifier.pub
# Re-run every arm offline against the same source tree:
ow replay config-better-control-XDG_CONFIG_HOME/manifest.json --project PATH/TO/PROJECT --public-key verifier.pub
# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:
ow review config-better-control-XDG_CONFIG_HOME --decision accepted --reason "reproduced locally"
```
