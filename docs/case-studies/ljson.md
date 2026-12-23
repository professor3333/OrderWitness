# Case study: a rejected mechanism on ljson

Evidence labels: **[ACTUAL RESULT]** is a measurement made here. **[PUBLISHED]** is attributed to a source.
**[READING]** is an interpretation that fits the results but was not tested as such. **[NOT YET TESTED]** marks what
these runs do not establish.

## Summary

[PUBLISHED] iPFlakies records order-dependent pairs in `daknuett/ljson` at revision
`1d3dc13001d9d2f61bcfbf9d5c5b16d44fb8076e`
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)). The project is licensed AGPL-3.0, so its
source is not redistributed here. Only identifiers, paths, line numbers and digests appear.

[ACTUAL RESULT] Restoring one value after the polluter rescues the victim, 3 of 3. Over five days, three deciders
claimed that value as the cause:
- the fixed policy, on 2026-12-15;
- a 1.5B model, on 2026-12-17;
- a 7B model, on 2026-12-20, under the job policy whose gate admits a claim only after a rescue.

The independent verifier signed **order witness only** for both distinct claims, for two different reasons, and the
later claims named handles it had already judged. The pair stands, and no cause is claimed. This is what the transfer
arm is for: a restore shows that a value is *enough to rescue* the victim, not that it *causes* the failure.
[wcraas_common](wcraas_common.md) is the mirror case: a value whose transfer reproduces the failure, but whose restore
does not rescue.

## The incident

ljson was position 12 of the pre-registered screening sample (batch 2). Two of its three recorded pairs were confirmed
([screening ledger](../../results/screening/README.md)). The incident used here is
[`ljson-delete`](../../benchmark/public/ljson-delete.json), and its provenance is `reconstructed`:

- **Order:** 14 tests, ending with the victim.
- **Victim:** `test/test_ljson_disk.py::test_delete`.
- **Polluter:** `test/test_ljson_mem.py::test_unique_check`, the one iPFlakies records.
- **Signature:** call phase, `builtins.ValueError`, raised at `ljson/base/disk.py:112`.
- **Guest:** Python 3.6, pytest 7.0.1, on a scratch copy of the tree, as for every incident screened from position
  10.

[ACTUAL RESULT] What the polluter changes, from the screening notes: the polluter takes a shallow copy of a dict in the
tests' data module and marks a column unique, and that also marks it in the shared original. It also adds a row. Both
objects are defined in `test/data.py`, and both test modules import them by name. That makes six names for two values:
`header_descriptor` and `data`, each bound in `test.data`, `test.test_ljson_mem` and `test.test_ljson_disk`.

## Four checks of one idea

| Date | Who proposed it | Handle | alone · pair · restore · sham · transfer | Outcome |
|:--|:--|:--|:--|:--|
| 2026-12-07 | curator, ADR 0011 stage 2 | `attr:test.data:header_descriptor` | pass · target · **other failure** · target · **pass** | order witness only (controller-side) |
| 2026-12-07 | curator, ADR 0011 stage 2 | `attr:test.data:data` | pass · target · pass · target · **other failure** | order witness only (controller-side) |
| 2026-12-15 | the fixed policy, job policy 4 | `attr:test.test_ljson_disk:data` | pass · target · pass · target · **invalid** | **signed order witness only**, seed 840606055 |
| 2026-12-17 | the 1.5B model, job policy 4 | `attr:test.data:data` | pass · target · pass · target · **other failure** | **signed order witness only**, seed 2021217695 |

Every cell is three of three trials. Each signed verdict is checked against the published verifier key on every
commit, by `tests/unit/test_published_results.py::test_the_job_loop_mechanism_claims_were_verified_and_signed`.
Sources:
- [attribute handles](../../results/attribute-handles/README.md);
- [policy 4 development run](../../results/job-loop-policy4/README.md), verdict in
  [`signed/`](../../results/job-loop-policy4/signed/);
- [the two local models](../../results/job-loop-models/README.md), verdict in
  [`signed/`](../../results/job-loop-models/signed/).

[ACTUAL RESULT, 2026-12-20] Under job policy 6, all three arms claimed a `data` binding again: the fixed policy
`test.test_ljson_disk:data`, and both models `test.data:data` ([record](../../results/job-loop-policy6/README.md)). Each
claim named a pair, handle, image and tree the verifier had already judged. No new verdict was asked for, and each is
recorded as not supported.

### Why the two signed refusals differ

- **The fixed policy's claim: the transfer could not run.** The transfer arm's donor replays the polluter alone and
  captures the handle's value after it. The polluter's run never imports `test.test_ljson_disk`, so the donor had no
  binding there to capture. All three transfer trials were `donor_invalid`. An arm that cannot run cannot support a
  claim, so the verifier withheld the mechanism. Its declaration had expected a transfer that fails differently. The
  verdict held, the declared reason did not, and the record says so.
- **The 1.5B's claim: the transfer ran and gave the wrong failure.** `test.data` is loaded in the polluter's run, so
  the donor captured `data` and the receiver applied it before a clean victim. The victim failed 3 of 3, but with
  `builtins.AssertionError` at `test/test_ljson_disk.py:291`, not the incident's `ValueError` at
  `ljson/base/disk.py:112`. The changed `data` is not enough to reproduce the failure.

## What the controls say together

[READING] One account fits all four controller-side observations. The failure needs both changes: the uniqueness
mark in `header_descriptor` and the extra row in `data`.
- Restoring `data` removes the duplicate row, and the victim passes.
- Restoring `header_descriptor` leaves the row without the mark, and the victim fails differently.
- Transferring `data` alone brings the row without the mark, and the victim fails differently again: the signed
  verdict's `test_ljson_disk.py:291`.
- Transferring `header_descriptor` alone brings the mark without the row, and the victim passes.

[NOT YET TESTED] Every arm intervenes on one handle, so an interaction of two values cannot be tested, let alone
supported. A two-handle claim would need its own decision record, its own sham and its own transfer. Until then the
honest result is the one the verifier signed: an order witness with the cause field empty.

## What a maintainer gets

- **A pair that reproduces.** The victim passes alone, and fails after `test_unique_check` with the incident's
  signature, 3 of 3 each, in fresh containers.
- **Two signed verdicts that say which values are not the cause on their own, and why.** Neither can be read as a
  cause.
- **The pointer the screening notes give:** a shallow copy of shared test data. This is a lead to check, not a
  finding.

## What this does not show

- **Accuracy on unseen incidents.** ljson is a development incident, read during screening and run by every job
  policy. Its pair is public in iPFlakies, so contamination is HIGH for any model.
- **That the gate is useless.** Job policy 6 offers a claim only after a rescue, which removed the claims a model
  made against its own restores. ljson shows the limit of that rule: a rescue is necessary, not sufficient.
- **A fix.** OrderWitness never edits source. Whether the test should copy deeply, or the data module should hand out
  fresh objects, is the maintainer's call.
