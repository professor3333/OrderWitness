# Verdicts signed for the case studies

[ACTUAL RESULT, 2026-12-23] Claims a curator made to illustrate a case study, each signed by the independent verifier
like any job's claim. None counts in an evaluation: every incident here is a development incident.

## wcraas_common: a partial verdict

For the [case study](../../docs/case-studies/wcraas_common.md). The incident is
[`wcraas_common-env`](../../benchmark/public/wcraas_common-env.json). The polluter writes four environment variables,
and the claim names one of them, `env:COTTONTAIL_HOST`.

**Expected before the run:** order witness only, with restore failing differently at line 21 and transfer
reproducing the target. That is what the controller-side five-arm check of the same handle gave on 2026-12-06
([record](../search-heldout/README.md#a-partial-verdict-one-key-cannot-explain-four)).

**Run:** `ow freeze`, then `ow-verifier verify`, at 05:09Z, with the code of `v0.7.0`. The commits after the tag
changed only docs and results. Same tree (`a9f79298…`, as in the [recipe](../../recipes/wcraas_common/source.json))
and same image (`sha256:d1d786ba…`) as every recorded job on this incident. Load average 7.1 before and 5.7 after.

| Arm | 3 trials each | Meaning |
|:--|:--|:--|
| alone | pass 3/3 | the victim passes on its own |
| pair | target 3/3: `AssertionError` at `tests/test_wcraas_common.py:20` | the order witness holds |
| restore | **other failure 3/3:** `AssertionError` at `tests/test_wcraas_common.py:21` | with `host` restored, the victim fails on the next assertion |
| sham | target 3/3 | the restore hook alone changes nothing |
| transfer | target 3/3, at line 20 | the `host` value alone reproduces the failure in a clean victim |

**Verdict: order witness only**, seed 1301522932, chosen by the verifier and signed by key `4f921ebf…`
([candidate](signed/wcraas_common-env.candidate.json), [verdict](signed/wcraas_common-env.verdict.json),
[freeze log](wcraas_common-env.freeze.log), [verify log](wcraas_common-env.verify.log)). As expected.
`$RUN` in the logs stands for the local run directory.
