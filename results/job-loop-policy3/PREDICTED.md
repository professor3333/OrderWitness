# Job policy 3: expected outcomes, declared before the run

Policy 3 makes two changes to policy 2 ([ADR 0017](../../docs/decisions/0017-searching-policy.md)):
- names spelled with `PASS` or `PWD` are refused as credentials ([#69]);
- with no model, the polluter's keys are restored in a new order: a key the victim's code names first, then the keys
  sharing most words with the victim's node ID, then issue order ([#70]).

The search for the polluter is unchanged. So on the same 13 development incidents, images and source trees as
`results/job-loop-search/`, the fixed arm (no model) should give the outcomes below. This file is committed before the
run, and the run's results are published whether or not they match.

| Incident | Policy 2: claim, restores, replays paid | Policy 3, expected |
|:--|:--|:--|
| config-better-xdg-cache | mechanism `XDG_CACHE_HOME`; restores H3, H4, H5; 12 | the same mechanism; one restore, the cache key first; **10** |
| wcraas_common-env | order witness; restores H1–H4; 7 | order witness; `COTTONTAIL_PASS` not issued, so three restores; **6** |
| the other 11 | as published | unchanged: the same polluter, claim and replays paid |

In total: the same 3 mechanisms and 10 order witnesses, with 3 fewer replays paid (86 → 83).

The model arm runs too, for comparison with policy 2's, but with no prediction. The model is asked only when the
polluter writes two or more keys, and its choices are not predictable from the policy.

[#69]: https://github.com/professor3333/OrderWitness/issues/69
[#70]: https://github.com/professor3333/OrderWitness/issues/70
