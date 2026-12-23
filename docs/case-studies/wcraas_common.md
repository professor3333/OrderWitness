# Case study: a partial verdict on wcraas_common

Evidence labels: **[ACTUAL RESULT]** is a measurement made here. **[PUBLISHED]** is attributed to a source.
**[READING]** is an interpretation that fits the results but was not tested as such. **[NOT YET TESTED]** marks what
these runs do not establish.

## Summary

[PUBLISHED] iPFlakies records an order-dependent pair in `WCraaS/wcraas_common` at revision
`af209ab412c18473edfaaf2871eef9c0357b91e9`
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)). The project is MIT-licensed. Its source is not
copied here, as for every project.

[ACTUAL RESULT] The polluter's `COTTONTAIL_HOST` value, transferred alone into a clean victim, reproduces the failure
3 of 3. Restoring it after the polluter does not rescue the victim: it fails on the next line instead, 3 of 3. The
independent verifier signed **order witness only**. The pair reproduces, and the cause field stays empty.

This is the mirror of [ljson](ljson.md):

| | Restore rescues the victim | Transfer reproduces the failure | Verdict |
|:--|:--:|:--:|:--|
| ljson, `data` | yes | no | order witness only |
| wcraas_common, `COTTONTAIL_HOST` | no | yes | order witness only |
| a supported mechanism, e.g. [parse_it](parse_it.md), `TEST_ENV` | yes | yes | mechanism supported |

A single handle is claimed as the cause only when it passes both tests, with the sham showing that the hook itself
changes nothing.

## The incident

wcraas_common was position 4 of the pre-registered screening sample, in the first batch, and was confirmed 3/3 and
3/3 ([screening ledger](../../results/screening/README.md)). The incident is
[`wcraas_common-env`](../../benchmark/public/wcraas_common-env.json), and its provenance is `reconstructed`:

- **Order:** 7 tests, ending with the victim.
- **Victim:** `tests/test_wcraas_common.py::test_default_env_load`.
- **Polluter:** `tests/test_wcraas_common.py::test_custom_env_load`.
- **Signature:** call phase, `builtins.AssertionError` at `tests/test_wcraas_common.py:20`.
- **Guest:** Python 3.7, pytest 4.6.5.

[ACTUAL RESULT] The polluter sets four environment variables: `COTTONTAIL_HOST`, `PORT`, `USER` and `PASS`. It never
restores them. The victim asserts the four defaults in turn, `host` first, at line 20.

## The five arms

[ACTUAL RESULT, 2026-12-23] Signed by the independent verifier, schedule seed 1301522932
([record](../../results/case-studies/README.md)):

| Arm | 3 trials each | Meaning |
|:--|:--|:--|
| alone | pass 3/3 | the victim passes on its own |
| pair | target 3/3, at line 20 | the order witness holds |
| restore `COTTONTAIL_HOST` | **other failure 3/3, at line 21** | with `host` restored, the victim fails on `port` |
| sham | target 3/3 | the hook alone changes nothing |
| transfer `COTTONTAIL_HOST` | target 3/3, at line 20 | the `host` value alone reproduces the failure |

The same five arms gave the same outcomes in a controller-side check on 2026-12-06
([record](../../results/search-heldout/README.md#a-partial-verdict-one-key-cannot-explain-four)). The signed verdict is
re-checked on every commit, by
`tests/unit/test_published_results.py::test_the_partial_verdict_on_wcraas_is_signed_and_restore_moves_the_failure`.

## What the jobs did

[ACTUAL RESULT] Every job policy, on its own, ended at the same order witness:
- **Fixed policy.** It found the polluter, then restored the keys it may issue, one at a time. None rescued the
  victim, so it froze the witnessed pair as `inseparable`: under policy 2, four keys and 7 replays; from policy 3, three
  keys and 6 replays, once `COTTONTAIL_PASS` was refused as a credential-like name
  ([policy 3](../../results/job-loop-policy3/README.md)).
- **Models.** Under policy 2, the 1.5B restored `COTTONTAIL_USER`, then claimed it as the mechanism, though that
  restore had just failed. The submission gate refused the claim, and the model settled for the order witness
  ([policy 2](../../results/job-loop-search/README.md#what-the-model-did)). Under policies 4 to 7, both models ended at
  the order witness. With code tools, the 1.5B located the polluter's write of `COTTONTAIL_HOST` and claimed the
  witness without restoring it ([policy 7](../../results/job-loop-policy7/README.md)).

Ranked search found the polluter in 3 replays, against 6 for plain narrowing
([held-out search](../../results/search-heldout/README.md)), because the polluter's own source names the key it
writes.

## What the controls say together

[READING] Each of the four keys is enough to fail the victim, because the victim asserts each default. Restoring any
one leaves the others. So no single restore can rescue it, while a single transfer can reproduce the first failing
assertion. The victim is rescued only when all four values are back, and the cause is all four keys together.

[NOT YET TESTED] That reading. A restore of all four keys at once would test it, but each arm intervenes on one handle.
Claiming a set of handles would need its own decision record, its own sham and its own transfer. Even then, a
credential-like name such as `COTTONTAIL_PASS` is never issued, so a set that includes it could not be claimed.

## What a maintainer gets

- **A pair that reproduces,** 3 of 3 each way, in fresh containers.
- **A signed verdict showing that the host value is enough to fail the victim** (transfer) **but not the only
  change it depends on** (restore). Together they point to the four variables the polluter sets and never unsets. That
  is a lead, not a claimed cause.

## What this does not show

- **Accuracy on unseen incidents.** wcraas_common was held out once, for ranked search, and has been a development
  incident ever since. Its pair is public in iPFlakies, so contamination is HIGH for any model.
- **A fix.** OrderWitness never edits source. Whether the polluter should restore the environment, or use pytest's
  `monkeypatch`, is the maintainer's call.
