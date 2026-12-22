# Rolling back a release

If a release turns out to be wrong, go back to the one before it, then fix forward with a new release
([ADR 0039](../decisions/0039-rolling-back-a-release.md)). Tags and releases are never moved or deleted.

## 1. Keep the newer ledger aside

A release reads only the ledger schemas it knows. The previous release refuses a ledger written by a newer one, says
which schema it found, and changes nothing. Leave that ledger where it is and give the older release a new one:

```bash
ow status --ledger runs/jobs.db       # before rolling back: the runs the ledger holds
```

If you took `ow backup` before upgrading, the older release can restore that backup instead, provided it has
`ow restore`; release 0.5.0 does not, so rolling back to it always starts a new ledger.

## 2. Install the previous release from its assets

```bash
gh release download v0.5.0 -R professor3333/OrderWitness \
  -p 'orderwitness-0.5.0-py3-none-any.whl' -p SHA256SUMS
shasum -a 256 -c --ignore-missing SHA256SUMS     # must say OK
uv tool install --force ./orderwitness-0.5.0-py3-none-any.whl
ow --version
```

The release carries its own job policies, prompts, model pins and image recipes, so the policy and image pair goes
back with it.

## 3. Check the rollback

- Run one known incident in a new ledger and compare the claim with the one you expect.
- Replay a published bundle with `ow replay`, pinning the verifier's public key, and compare the verdict with the
  signed one.

## 4. Roll forward

Install the fixed release the same way. It opens the ledger you kept aside, and its jobs replay from their record
(`ow investigate ... --replay`).

## Rehearsed

On 2026-12-22 this was rehearsed from commit `b079779` (ledger schema 6) back to 0.5.0 (schema 1), and forward again
([record](../../results/rollback/README.md)). Going back took under 3 seconds: download 1.7 s, install 0.7 s, and
0.5.0's refusal of the newer ledger 0.4 s, which left the ledger's file unchanged. 0.5.0 then made the same parse_it
claim in a new ledger and replayed three signed bundles to their verdicts. Rolling forward, the newer build replayed
its job from the ledger it had kept, paying for nothing.
