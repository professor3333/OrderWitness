# Job policy 4 on held-out incidents

[ACTUAL RESULT, 2026-12-16, held-out incidents] `ow investigate` with job policy 4
([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md), stage 4), the fixed policy alone with no model, on
the five incidents of screening positions 60–69. The incidents, what is reported and the expected outcomes were
committed in [`DECLARED.md`](DECLARED.md) at `d03ff9d`, and pushed at 02:35:19 UTC, before the first job started at
02:35:46. The jobs ran at that commit, each with the declared policy hash (`56e96469…`), on its recipe's image and
source tree, under the default budget. Before these jobs, only screening and the held-out search had run on the five
incidents, and nobody had read their sources for their state. Their pairs are public in iPFlakies, so each is graded
HIGH for contamination ([benchmark index](../../benchmark/public/README.md)).

**Two of the five end as verified mechanisms, and both were reached through observed attributes.** Policy 3 would
have explained neither: the static reading names no shared state in any of the five captured orders.

| Incident | Polluter | Named by the observing replay | Restores, in order | Claim and verdict | Replays (declared floor) | Wall time |
|:--|:--|:--|:--|:--|:--:|--:|
| `engfmt-constants` | `test_text_processing` | `engfmt:Spacer` | `Spacer`: rescued | mechanism `attr:engfmt:Spacer`, **supported**, 15/15 arm outcomes, seed 971211855 ([verdict](signed/engfmt-constants.verdict.json)) | 5 (4) | 10 s |
| `policyuniverse-expand` | `test_expand_minimize_over_policies_1` | `EXPANDED_POLICIES_1` and `EXPANDED_POLICY_1`, in the test module | `EXPANDED_POLICIES_1`: target failure; `EXPANDED_POLICY_1`: rescued | mechanism `attr:policyuniverse.tests.test_expander_minimizer:EXPANDED_POLICY_1`, **supported**, 15/15, seed 1581349818 ([verdict](signed/policyuniverse-expand.verdict.json)) | 10 (8) | 28 s |
| `PyJsonFriendly-test-01` | `test_04` | nothing | none | order witness | 7 (7) | 21 s |
| `l293d-force-selection` | `test_pins_string_list` | nothing | none | order witness | 6 (6) | 16 s |
| `sporco-plot` | none found | not reached | none | none: the job closed **inconclusive** (`not_reproducible`) | 3 (9) | 61 s |

In total: 31 replays and 136 s, with no model decision and no tokens. The job reports are in [`fixed/`](fixed/), and
[`jobs.json`](jobs.json) names each job's image, source tree and policy hash.

## Against the declaration

1. **The polluter is the held-out search's: held on four of five.** sporco's job found no polluter, because it never
   got past its references (below).
2. **No environment key is restored: held on all five.**
3. **Replays: held exactly on the four that searched.** Each paid the search's replays, one observing replay, and one
   per attribute restore. sporco's job paid 3, not 9 or more.
4. **Attributes: no expectation was declared.** Two pairs named attributes, engfmt one and policyuniverse two, and
   both ended as verified mechanisms. PyJsonFriendly's and l293d's observing replays named nothing.
5. **Not triggered.** policyuniverse's binding is in a test module, but in the polluter's own module, which the
   donor's run imports. The donor had the value, and transfer reproduced the failure 3/3.

## sporco: the replay limit, not the order

| Step | Replay | Result |
|:--|:--|:--|
| 1 | the victim alone | pass, 3.6 s |
| 2 | the 14-test captured order | **timeout** at 15 s |
| 3 | the same again | **timeout** at 15 s |

Two references that do not hold end a job. The warm-up collection ran first, as declared. The held-out search had
reproduced this incident about six minutes before the job started: its opening replay of the same order took 12.8 s
and 13.3 s, and 15.3 s and 15.5 s on two cold attempts. The declaration said that a replay past the limit is not an
infrastructure failure, so the job was not rerun, and it counts as inconclusive in every total here.

The stop reason, `not_reproducible`, overstates what happened. Neither reference observed anything contrary: a
timed-out replay observes nothing. [#96](https://github.com/professor3333/OrderWitness/issues/96) proposes a separate
reason for references that time out. The record keeps the reason the job wrote.

## What the two mechanisms are

Read from the sources after the run:

- **engfmt.** The polluter calls `set_preferences(spacer='', output=None)`. That rebinds the module global `Spacer`,
  through a `global` statement inside the package, to an empty string. The victim formats physical constants and
  expects a space between each number and its unit. The static reading does not follow calls into the package, so
  ranked search had no hypothesis here.
- **policyuniverse.** The polluter passes the test module's own `EXPANDED_POLICY_1` dict to
  `expand_minimize_over_policies`, without the copy its neighbouring tests make, and the call changes the dict in
  place. The victim, `test_expand_1`, compares its result against that dict.

## What this shows, and what it does not

- **Coverage on incidents nobody inspected.** Policy 4 verified 2 of 5, where policy 3's rule would have verified none.
  In the development run it verified 9 of 32. Five incidents cannot measure a rate.
- **There are no mechanism labels to score against.** The independent verifier's five arms are the check on each
  claim. A supported mechanism shows that one sufficient handle was found, not that it is the only one.
- **These five have now been seen by the job loop.** They are development cases for any later policy, and a fresh
  held-out set needs screening from position 70 onward
  ([#83](https://github.com/professor3333/OrderWitness/issues/83)).
