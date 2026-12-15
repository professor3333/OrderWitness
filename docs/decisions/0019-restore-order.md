# ADR 0019: Job policy 3, the order of restores and the credential spellings

- **Status:** Accepted
- **Date:** 2026-12-15
- **Amends:** [ADR 0017](0017-searching-policy.md)
- **Amended by:** [ADR 0020](0020-observed-attribute-handles.md): the same order covers observed attribute handles

## Context

Under job policy 2 ([ADR 0017](0017-searching-policy.md)), once the search has a witnessed pair, the fixed policy
restores the environment keys the polluter writes one at a time, in issue order. Handles are issued by suspect,
strongest first, and each suspect's keys follow the static reading's write order. Two things in the policy 2 results
called for a change.

- **The order ignored the victim.** On config-better, the polluter writes `XDG_DATA_HOME`, `XDG_CONFIG_HOME` and
  `XDG_CACHE_HOME`, in that order. The victim is `TestLinuxNoXDG::test_noxdg_cache`, and its failure is explained by
  the cache key. The policy restored it third, paying two replays that a reading of the victim's name would have
  skipped. The blueprint's ranking for the context pack (§13) puts direct key matches first, then lexical overlap.
- **The credential policy missed short spellings.** It refused `PASSWORD` and `PASSWD` but not `PASS` or `PWD`. So
  wcraas_common's `COTTONTAIL_PASS` was issued as a state handle and restored once
  ([#69](https://github.com/professor3333/OrderWitness/issues/69)). Values never leave the guest, but credential-like
  names are meant to stay out of jobs, prompts and reports.

## Decision

**Policy 3 restores the polluter's keys in this order** ([#70](https://github.com/professor3333/OrderWitness/issues/70)):

1. a key the victim's code names as a string literal, in its body, implicit setup or helpers;
2. then the keys sharing most words with the victim's node ID (module path, class and function), split at case
   changes and punctuation, ignoring `test`, `tests`, `py` and single letters;
3. then issue order.

The victim's string literals come from the same static reading as the ranking. The CLI passes them to the job as an
input, so the controller reads no source itself. Only the order of paid restores changes. The issued handles, their
IDs, the model's prompt and its schema are as in policy 2, and a model, when given, still chooses among the same
handles.

**Names containing `PASS` or `PWD` are refused as credentials,** everywhere the policy applies: declared environment
variables, state handles and the parts of attribute handles. This changes which handles a job issues.

**Both changes make policy version 3.** A job's identity includes the policy version. So the same incident run again
under policy 3 starts a new job, rather than resuming one recorded under policy 2.

## Measured

[ACTUAL RESULT, development cases only] Before the run, the expected outcomes on the thirteen development incidents
were written down and committed ([`PREDICTED.md`](../../results/job-loop-policy3/PREDICTED.md)). The prediction:
- every polluter and claim unchanged;
- config-better's cache key restored first (12 replays to 10);
- wcraas_common's `COTTONTAIL_PASS` no longer issued (7 to 6);
- 86 replays in total, down to 83.

The fixed arm gave exactly that ([results](../../results/job-loop-policy3/README.md)):
- 3 mechanism claims and 10 order witnesses, each with the same polluter and handle as under policy 2;
- 83 replays.

The independent verifier signed all three mechanism claims again. The model arm, run for comparison, behaved as under
policy 2: 2 mechanisms and 11 order witnesses, from 6 decisions.

## Consequences

- The fixed policy finds config-better's mechanism with one restore instead of three. On the other eleven development
  incidents nothing changes, because the polluter writes at most one key the job can issue.
- The overlap rule is lexical. A decoy key that shares words with the victim's name will be restored first, and costs
  one replay more than issue order would. It never changes the claim: a claim still needs the restore to rescue the
  victim, and the verifier still checks it.
- The rule was developed on development incidents only. How often it helps elsewhere is unmeasured. The held-out run
  ([#72](https://github.com/professor3333/OrderWitness/issues/72)) will report it, but of the 19 held-out incidents the
  static reading finds a polluter writing a literal environment key in only one, clashogram. The policy's coverage,
  more than its order, now limits what it can explain. Most held-out mechanisms act through module attributes or
  library calls ([#71](https://github.com/professor3333/OrderWitness/issues/71)).
