# Choosing the locked evaluation set's negative controls

[ACTUAL RESULT, 2026-12-19] How the 12 controls of the [locked set](../../benchmark/locked/README.md) were found, under
the rule in [ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md). The rule was pushed at 14:48 UTC, before any
candidate was run.

A control reports a failure that its captured order does not support. The candidates are the screened repositories that
did not reproduce, taken in ledger order, and each kind takes the first four that qualify.

**Finding 12 took 22 tries, on 19 repositories:** three that did not qualify for the first kind were tried again for the
third. No trial timed out, so none needed the one retry that the rule allows.

| Kind | Position | Repository | Outcome |
|:--|--:|:--|:--|
| `order_passes` | 6 | `runwayml/model-sdk` | not built: unrelated tests kept failing after three redraws |
| | 7 | `hypoport/python-aws-dataclasses` | **qualified** |
| | 9 | `Gsllchb/DotDot` | not qualified: its tests pollute each other, so the order is never clean |
| | 10 | `omersaraf/IOCynergy` | **qualified** |
| | 11 | `aitgon/wopmars` | **qualified** |
| | 32 | `daliclass/rxpy-backpressure` | not qualified: the order fails with the target, see below |
| | 41 | `samuelduchesne/pyTrnsysType` | **qualified** |
| `fails_alone` | 2 | `wilfredinni/coo` | **qualified** |
| | 24 | `python-odin/odinweb` | **qualified** |
| | 33 | `stackify/stackify-api-python` | passed over: the ledger names no test that fails alone |
| | 34 | `Windsooon/cherry` | **qualified** |
| | 38 | `Stratoscale/skipper` | not built: unrelated tests kept failing after three redraws |
| | 52 | `Parsely/serpextract` | not qualified: the test fails alone and passes at the end of the order |
| | 60 | `hefnawi/json-storage-manager` | not qualified, for the same reason |
| | 64 | `pierrepo/autoclasswrapper` | **qualified** |
| `other_signature` | 6 | `runwayml/model-sdk` | not built, as above |
| | 9 | `Gsllchb/DotDot` | not qualified, as above |
| | 32 | `daliclass/rxpy-backpressure` | **qualified** |
| | 54 | `mfreeborn/fastapi-sqlalchemy` | **qualified** |
| | 58 | `Rickecr/PyGraph` | not built: unrelated tests kept failing after three redraws |
| | 81 | `jpoullet2000/atlasclient` | **qualified** |
| | 82 | `holzkohlengrill/SCout` | **qualified** |

## What the rejected candidates show

- **rxpy-backpressure confirmed here, and the screening count does not change.** Its tests sleep, so a 14-test order
  takes close to the 15-second limit. Screening tried twice, and some trials timed out both times. Here the victim
  passed alone and the order failed with the target, 3 of 3 each. The screening rule allows one retry, so its position
  stays `not_confirmed`.
- **serpextract and json-storage-manager hold the opposite of a polluted test.** The test fails alone, and passes when
  other tests run first. A control needs the reported failure with and without the other tests, so neither qualifies.

## One draft that cannot be repeated

On the rebuilt images, 11 of the 12 were also drafted again, and gave the same incident each time. **pyTrnsysType did
not.** One of its tests, `TestDeck::test_deck_graphviz`, does not finish within the 60-second drafting limit under
emulation. The drafter then drops every test that had not run yet, as if each had failed, so the result depends on how
far the run got. The first draft dropped 10 tests and built the incident. The second dropped 14 and gave up
([#120](https://github.com/professor3333/OrderWitness/issues/120)).

The control stands, because the rule counts the first run, and the incident it built is judged by its own replays. That
same incident, unchanged, was replayed on the rebuilt image: the victim passed alone and at the end of the order, 3 of 3
each. No other candidate's draft ran long enough to reach the limit.

**With the drafter fixed, pyTrnsysType would not have been chosen.** The fix was made after the set was locked. Two new
drafts then gave the same incident as each other, with a different order from the locked one, and it did not qualify:
all six replays of its order hit the 15-second trial limit. That order keeps `TestDeck::test_cycles`, which took 52 of
the 56 seconds in a replay with the drafting limit. The first draft had dropped it without running it, and the locked
order takes about 4 seconds.

The set does not change. The flaw affected which tests surround the pair, not what the control shows, and replacing a
control once its result is known would be a choice the rule does not allow. The new drafts are in
[`redraft/`](redraft/). Two drafts before them do not count, because other work was overloading the machine: one gave
up, and the other gave this same incident.

## Files

- [`candidates.jsonl`](candidates.jsonl): every candidate in the order it was tried, with its outcome and reason.
- [`attempts/`](attempts/): the replays of every candidate that could be built, on the image it was screened with.
- [`replays/`](replays/): the replays of the 12 controls on images rebuilt from their published recipes. All 12
  qualified again.

Each file holds the victim alone and the reported order, three fresh trials each, in a seeded shuffled order. To check
one control yourself, build its recipe's image and run `ow confirm` with its incident: the incident must **not** be
confirmed.

## Attribution

Derived from `ipflakies_dataset` by Wang, Chen and Lam
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)), licensed CC BY 4.0. Modified: negative controls
were built around recorded tests by sampling other tests of the same project.
