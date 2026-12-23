# ADR 0049: The analysis of the paired comparison, fixed before the locked run

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0023](0023-locked-evaluation-set.md), [ADR 0025](0025-comparison-arms.md)

## Context

The locked set's declaration must name its primary endpoint, its margin and its analysis before any policy runs on the
set (ADR 0023). The blueprint asks for:

- the paired difference in verified rate, with a paired median difference in runner time;
- the discordant-task table;
- a bootstrap over repository clusters, keeping each task's pairs and averaging seeds within a task;
- raw per-repository results and leave-one-repository-out sensitivity;
- false mechanism claims on the negative controls, with the denominator beside every zero;
- cost per success, undefined when nothing succeeds.

Until now each comparison was counted by a script written for that run. Results described in prose are easy to
present selectively. So the analysis should exist as code, tested on development results, before the run it is for.

## Decision

**`ow compare` reads a table of outcomes and compares two of its arms.** One row is one attempt of one arm on one
incident: its repository, its kind (`positive` or `control`), a seed, what the arm claimed and what the verifier said,
and what the attempt used (replays, runner seconds, decisions, API spend). How the table is filled is the run's own
protocol and is declared with it. The analysis takes the table as given and refuses one that is incomplete.

**The unit is the incident.** An arm's score on a positive is the share of its seeds that end with a mechanism the
verifier supports. A fixed arm has one seed, so its score is 0 or 1. Repeats of one incident never count as more
incidents.
- Every positive must have at least one row for each arm compared. A missing row is an error, not an exclusion.
  Timeouts, abstentions and lost jobs are rows that score 0.
- An incident has exactly one repository, and an arm does not repeat a seed on one incident.

**The estimate** is the mean over positives of the treatment's score minus the control's.

**The interval is a percentile bootstrap over repositories.**
- Each resample draws as many repositories as there are, with replacement, from a `random.Random` seeded with the
  declared seed. It keeps every incident of each repository drawn.
- The estimate of a resample is the sum of its incidents' differences divided by the number of its incidents.
- With `R` resamples sorted, and α = 1 − confidence, the interval runs from the value at position ⌊R·α/2⌋ to the one at
  ⌈R·(1 − α/2)⌉ − 1, counting from 0. The defaults are 10,000 resamples and 95%.
- The same draws give the interval of the paired median differences in replays and runner seconds.

**The decision** compares the interval with the declared margin `m`, the smallest gain worth having:

| Interval | Decision |
|:--|:--|
| lower bound above 0, upper bound at least `m` | `benefit` |
| lower bound above 0, upper bound below `m` | `benefit_below_margin` |
| lower bound at most 0, upper bound below `m` | `no_worthwhile_benefit` |
| lower bound at most 0, upper bound at least `m` | `inconclusive` |

When the decision is not `benefit`, the cheaper policy stays the default (invariant 16). The leave-one-repository-out
estimates are reported beside the decision and do not change it.

**The report also gives:**
- each arm's rate, with mechanism claims the verifier refused, order witnesses and incidents with no claim;
- the discordant table: incidents where the treatment scored higher, where the control did, where both had every seed
  supported, where neither had any, and ties between partial scores;
- each repository's incidents and both arms' supported counts;
- the estimate without each repository in turn;
- on the controls, each arm's mechanism claims, counted as false claims, with a one-sided Clopper–Pearson upper bound at
  the same confidence, so a zero comes with its bound;
- replays, runner seconds and API spend per supported mechanism over every attempt. With none supported, the
  figure is undefined and reported as such.

## Alternatives considered

- **A bootstrap over incidents.** Rejected. Incidents from one repository share code and fault families, so resampling
  them separately makes the interval too narrow. In the locked set each repository has one positive, so there the two
  coincide.
- **A significance test such as McNemar's.** Not used. The blueprint's question is whether the interval excludes 0 and
  how it relates to the margin. A p-value would add a second rule that could disagree with the first.
- **Withholding a `benefit` that one repository carries.** Not needed. A resample leaves out any one repository with a
  probability of (1 − 1/k)^k, about 37%, so when the gain rests on one repository a large share of resamples lose it,
  and the lower bound does not clear 0. A separate rule would almost never apply.
- **Fixing the margin here.** Rejected. The blueprint derives the margin from the cost of review in a pilot, which does
  not exist yet. The declaration names it, and the analysis takes it as an input.

## Consequences

- The declaration for #122 can cite a commit of this code and its parameters: the arms, margin, seed, resamples and
  confidence.
- With 24 single-repository positives, the interval is coarse. Every resample's estimate is a multiple of 1/24 when
  each arm has one seed, so a small difference can easily come out `inconclusive`.
- The analysis cannot see how a row was judged. If a row says a mechanism was supported, it trusts that. The
  published development runs say which signed verdict each supported row rests on, and a test checks those verdicts.
