# Case study: parse_it in its full repository (milestones 0 and 1)

Evidence labels: **[ACTUAL RESULT]** is a measurement made here. **[PUBLISHED]** is attributed to a source.
**[NOT YET TESTED]** marks what this run does not establish.

## Summary

[PUBLISHED] iPFlakies records an order-dependent pair in `naorlivne/parse_it` at revision
`886d7de0e74e67edc136411a5220e35c1149e743`
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)). The polluter
`test_envvar_defined_false_upper_case` sets an uppercase environment key. The victim `test_envvar_defined_false`
expects that key to be absent.

[ACTUAL RESULT, 2026-12-01] Replayed in its full repository, with real pytest collection, setup and teardown,
inside isolated containers:

| Check | Trials | Outcome |
|---|---|---|
| Full suite, natural order | 1 | 123 of 123 pass |
| Victim alone | 3 | pass, pass, pass |
| Reconstructed 14-test captured order | 3 | target failure ×3 |
| Polluter, then victim | 3 | target failure ×3: **order witness established** |
| Unrelated predecessor, then victim (control) | 3 | pass ×3: not a witness |
| Restore `TEST_ENV` before the victim | 3 | pass ×3 |
| Sham restore of an untouched placebo key | 3 | target failure ×3 |
| Transfer a fresh donor's `TEST_ENV` into a clean victim | 3 | target failure ×3: **mechanism supported** |
| Same five arms for the lowercase `test_env` (control) | 3 per arm | restore does not rescue, transfer does not reproduce: order witness only |

The target failure is `AssertionError` in the call phase at `test/test_prase_it.py:766`. A container trial took a
median of 0.5–0.7 s, including container start, so a full five-arm check takes about 11 s. Reports are in
[`results/milestone-0/parse_it/`](../../results/milestone-0/parse_it/) and
[`results/milestone-1/parse_it/`](../../results/milestone-1/parse_it/).

## Environment

- **Host:** macOS on Apple silicon. Containers run in OrbStack's Linux VM (aarch64), Docker Engine 29.8.2.
- **Isolation:** `ContainerRunner`, with no network, read-only source and root filesystem, an unprivileged user,
  all capabilities dropped, and resource limits ([ADR 0002](../decisions/0002-container-isolation-for-replays.md)).
- **Guest:** `python:3.8-slim@sha256:1d52838a…` with pytest 6.2.5 and the project's own pinned dependencies,
  hash-locked in [`recipes/parse_it/`](../../recipes/parse_it/). Local image ID `sha256:0f5c06d1…`. Image builds
  are not bit-reproducible, so another build gets another ID, and every report records the ID it ran in.
- **Source:** verified against the recipe's tree digest. The two files used by the blueprint's source slice match
  its SHA-256 digests exactly.

## What happened, step by step

1. **Dependencies.** The project pins `codecov==2.1.8`, which is no longer available from PyPI. It only uploads
   coverage reports, and no Python file in the project imports it, so it was excluded with the reason recorded.
2. **Collection.** pytest collects 123 tests. `unittest` methods are collected alphabetically, so the victim (#11)
   runs before the polluter (#12) in the natural order. That is why the project's own CI stays green, and why the
   pair surfaced only under randomized orders.
3. **Environment fidelity.** In the first natural-order run, 52 of 123 tests failed. They all read fixture files
   through `os.getenv("TEST_FILES_LOCATION", "test_files")`, a path relative to the working directory. The
   project's CI set `TEST_FILES_LOCATION=test/test_files` in `.travis.yml`. The incident now declares that
   variable in its runner environment, which is an allowlist that rejects credential-like and reserved names. With
   it, all 123 tests pass. The same CI file also holds encrypted deploy secrets, which are never carried over.
4. **Reconstructed incident.** No captured CI order exists for this pair. The curator sampled 12 unrelated tests
   from the real collection with seed 301, placed the polluter at position 1 and the victim last, and labelled the
   manifest `reconstructed` ([`benchmark/public/parse_it-envvar.json`](../../benchmark/public/parse_it-envvar.json)).
   Eleven tests run between the polluter and the victim, so a cleaner among them would have shown up.
5. **Confirmation.** `ow confirm` replayed the victim alone and the whole 14-test order, three fresh containers
   each in a seeded order. Every predecessor passed all its phases, and every prefix trial failed with the target.
6. **Order witness.** `ow witness` established the pair 3/3. The same check against the first test of the
   captured order, an unrelated predecessor, was not established: the victim passed after it in all three trials.

<p align="center">
  <img alt="Terminal output of ow witness on parse_it: the victim passes alone 3 of 3 and fails after the polluter 3 of 3; order witness established" src="../assets/witness-parse-it.svg" width="100%">
</p>

## The mechanism (milestone 1)

[ACTUAL RESULT, 2026-12-02] `ow verify` ran the five arms for the handle `env:TEST_ENV`, three fresh containers per
arm in a seeded order ([ADR 0003](../decisions/0003-five-arm-mechanism-verification.md)):

- **Restore.** The recorder snapshotted `TEST_ENV` when the session started, before the polluter ran (it was
  absent). It put that state back immediately before the victim's setup. The victim passed 3/3, and the recorder
  reported that the restore changed the key each time.
- **Sham.** The identical restore, aimed at the untouched placebo key `OW_SHAM_PLACEBO`, changed nothing. The victim
  still failed with the target 3/3.
- **Transfer.** Three fresh donor runs of the polluter each captured `TEST_ENV` after its teardown. Only that state
  was applied to a clean victim that never ran the polluter. It failed with the target 3/3.

All five arms held, so **the mechanism is supported**: the polluter's change to `TEST_ENV` is sufficient to break
the victim, and undoing it is sufficient to rescue it. The value itself never left the guests and controller
memory. Neither report contains it.

<p align="center">
  <img alt="Terminal output of ow verify on parse_it: all five arms hold for env:TEST_ENV. The victim passes alone, fails after the polluter, passes when TEST_ENV is restored, still fails after a sham restore, and fails when only a donor's TEST_ENV is transferred; mechanism supported" src="../assets/verify-parse-it.svg" width="100%">
</p>

**Control.** The polluter checks the lowercase spelling `test_env`, but never sets it. With `env:test_env` as the
handle, restore did not rescue the victim and transfer did not break a clean one, so only the order witness stood.
The verifier named the key that actually carries the state, not one that merely resembles it.

## Finding the polluter automatically

[ACTUAL RESULT, 2026-12-04] Given only the 14-test captured order, `ow search` found the polluter itself, without
the dataset's label. It replayed the order and the victim alone, then narrowed the predecessors with
order-preserving delta debugging ([ADR 0004](../decisions/0004-order-preserving-polluter-search.md)), and stopped
at `test_envvar_defined_false_upper_case` after **7 of its 24** container replays (about 4 s).

iPFlakies records three polluters for this victim: `test_envvar_defined_false_upper_case`,
`test_envvar_defined_true` and `test_envvar_defined_true_upper_case`. Only the first is in the reconstructed order,
and that is the one search found. The report is in
[`results/search/parse_it-envvar.json`](../../results/search/parse_it-envvar.json).

With `--strategy ranked`, a static reading of the tests scored the polluter 4: it writes `TEST_ENV`, and the
victim's source names `TEST_ENV`. No other predecessor writes shared state. Testing that single suspect confirmed
it in **3 replays** instead of 7
([`results/search-ranked/`](../../results/search-ranked/), [ADR 0007](../decisions/0007-ranked-polluter-search.md)).

## Signed by the independent verifier

[ACTUAL RESULT, 2026-12-05] The claim was frozen with `ow freeze` and handed to `ow-verifier`, which re-checked the
source tree, drew its own schedule seed (356061167) and replayed all fifteen trials itself
([ADR 0005](../decisions/0005-independent-signing-verifier.md)). It signed **mechanism supported** for
`env:TEST_ENV`, and **order witness only** for the `env:test_env` control. Both verdicts and the verifier's public
key are in [`results/signed/`](../../results/signed/), and anyone can check them with `ow check`. Both also ship
as evidence bundles in [`results/bundles/`](../../results/bundles/), each with a reviewer's report. Replayed offline
with `ow replay`, both reproduced their verdicts.

## Compared with the blueprint's source slice

The blueprint's measurement ran the two original test methods, extracted by AST, in fresh CPython 3.13.3 processes
without pytest or the rest of the repository. That covers all five arms, including restore, sham and transfer.

These runs cover the full repository with real pytest collection, fixtures, setup and teardown, the project's
pinned dependencies on Python 3.8, and isolated containers, for all five arms. Both the order witness and the
`TEST_ENV` mechanism reproduce outside the slice. One difference: the slice wrote the transferred value directly,
while here it was captured from fresh donor runs.

## Reproduce

```bash
# 1. Fetch and verify the source (see recipes/parse_it/README.md), then build the guest image:
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt -t orderwitness-guest:parse_it-886d7de recipes/parse_it

# 2. Replay:
ow collect --project workspaces/parse_it --container orderwitness-guest:parse_it-886d7de
ow confirm --project workspaces/parse_it --incident benchmark/public/parse_it-envvar.json \
  --container orderwitness-guest:parse_it-886d7de --json confirm.json
ow witness --project workspaces/parse_it --incident benchmark/public/parse_it-envvar.json \
  --polluter test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case \
  --container orderwitness-guest:parse_it-886d7de --json witness.json
ow search --project workspaces/parse_it --incident benchmark/public/parse_it-envvar.json \
  --container orderwitness-guest:parse_it-886d7de --json search.json
ow verify --project workspaces/parse_it --incident benchmark/public/parse_it-envvar.json \
  --polluter test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case \
  --handle env:TEST_ENV --container orderwitness-guest:parse_it-886d7de --json verify.json
```

## What this does not establish

- **Separation by operating-system account.** The verdicts are signed by the independent verifier, but on the
  development machine it ran as the same user as the controller (uid 501). Only its key's file permissions and
  the enforced import boundary separated them.
- [NOT YET TESTED] **Other architectures.** Only aarch64 was measured. The recipe resolves for Linux generally,
  but the amd64 build has not been run.
- **A captured incident.** The order is reconstructed around a known pair, not recorded from a real CI failure.
- **Evaluation value.** This is a disclosed, historical example graded HIGH contamination. It is a demo and
  development case, never a blind evaluation case.
- **Milestone 0 on its own.** This is one of the two full-repository pairs the exit test needs. The second is
  [identixone-python](identixone-python.md).
