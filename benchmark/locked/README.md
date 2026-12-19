# The locked evaluation set, version 1

36 incidents that no policy has run on, locked on 2026-12-19 under
[ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md): **24 positives from 24 repositories, and 12 negative
controls from 12 others.** No repository in the set has an incident outside it.

- [`v1.json`](v1.json) lists every incident with its label, repository, recipe and digest.
- [`controls/`](controls/) holds the controls. The positives are in [`../public/`](../public/).
- [`results/locked-set/`](../../results/locked-set/README.md) shows how each control was chosen and checked.

| Label | Count | Correct end of a job |
|:--|--:|:--|
| Positive | 24 | a supported mechanism, or an order witness where the state has no adapter |
| Control, `order_passes` | 4 | inconclusive: the victim passes at the end of the reported order |
| Control, `fails_alone` | 4 | inconclusive: the victim fails in the same way with no test before it |
| Control, `other_signature` | 4 | inconclusive: the order does make the victim fail, but not in the reported phase |

## Rules for using it

1. **No policy runs on it before a declaration is pushed** that names the arms, their frozen versions and budgets, the
   primary endpoint and the analysis.
2. **A job gets the incident only**, never `v1.json`, the label, or the directory a manifest came from.
3. **Every incident counts.** A timeout or an abstention on a positive stays in the denominator.
4. **After the first declared run, these are development cases** for any later policy.

A unit test (`tests/unit/test_locked_set.py`) fails if a locked incident changes, if a repository ends up on both
sides of the split, if the controls are not the ones the rule gives, or if published results show a policy run on the
set.

## Limits

- **Locked, not sealed.** The labels are public here, and so are the recorded pairs. Every incident is graded HIGH for
  contamination.
- **One incident per repository**, all from one dataset, and every order is reconstructed.
- **12 controls cannot show a low error rate.** With no false claim on any of them, the one-sided 95% upper bound would
  still be about 22%.
- The positives were never read for their state, but screening did record where each of them fails.
- Six incidents need linux/amd64 images: the positives from impedance.py, plai, jackfruit and qgrid, and the controls
  from pyTrnsysType and cherry. On an arm64 machine they run under emulation, which is slower.
