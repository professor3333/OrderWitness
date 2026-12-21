# ADR 0025: The arms of the paired comparison

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

The [locked set](0023-locked-evaluation-set.md) exists, and [job policy 6](0024-claim-only-what-was-rescued.md) is
frozen. The blueprint asks one question of them: does a model that chooses its next experiment find more verified causes
than the strongest method without one, at the same budget? That needs other methods to compare with, and a comparison is
only as fair as what each of them is given. So this record fixes what every arm gets before the missing arms are built
([#122](https://github.com/professor3333/OrderWitness/issues/122)).

## Decision

### What every arm shares

- The incident, guest image, source tree, 15-second replay limit and container limits.
- The job budget: 24 replays, 12 model decisions, 32,000 input tokens, 3,000 output tokens and 20 minutes. A replay that
  is lost or times out is charged.
- The same first step: the victim alone and the captured order, each tried again once if it disagrees. An arm that skipped
  this would look better on the positives and worse on the controls for a reason that has nothing to do with its search.
- The independent verifier, on every mechanism claim and with the same five arms. An arm's own verdict never counts.

### The arms

| Arm | Finds the polluter | Finds the state | Model |
|:--|:--|:--|:--|
| **Fixed** | job policy 6: the static reading's suspects first, then narrowing | restores the polluter's own handles, the likeliest first | none |
| **Plain** | narrowing alone | restores every handle of the job: the keys in order of name, then the attributes | none |
| **Adaptive** | as fixed | the model chooses which of the polluter's handles to restore, and when to stop | 7B |
| **General** | the model chooses every replay after the shared first step, from the same tools, except the observing one | the same model, in the same loop | 7B |
| **One-shot** | the model names it from the first context, with no further replay | in the same answer | 7B |
| **Existing tool** | detect-test-pollution, as its documentation says to run it | it does not look for state | none |

- **Plain is the blueprint's D0, and fixed is its D1.** Both may use the same handles: the environment keys that the
  tests in the order write literally, and the project attributes that an observing replay of the witnessed pair saw
  change. Plain is not told which test writes which key, or which names the victim uses. Those two facts are what the
  static reading adds, so the difference between the arms measures them.
- **One-shot goes to the verifier without a rescue of its own,** because it runs no experiment. It can name only
  environment keys: attributes are known only after an observing replay.
- **The general arm is a minimal loop of our own, not mini-SWE-agent.** That agent works through a shell. Giving it one
  would break the rule that a model's text never reaches execution, and taking it away would leave only its prompt.
- **The general arm gets the same observing replay as the others.** No model may ask for one
  ([ADR 0020](0020-observed-attribute-handles.md)), so the controller makes it once, on the first pair the model
  witnesses, and charges the job for it. Without it, the arm could never claim an attribute, for a reason that has nothing
  to do with its choices. It also has the guards of the adaptive arm: a claim is offered only after a rescue, a repeated
  probe is answered from its receipt, and two decisions in a row that teach nothing end the job. And it is offered only
  steps that can lead to a claim: no second run of the whole order, and no restore or claim before a pair is witnessed.
  Every claim needs that pair, so this takes no correct answer away.
- **A one-shot answer is a nomination, not a submission.** A submission rests on the job's own receipts, and that rule
  does not change. A nomination rests on none, and the report says so.
- **The commands** are `ow investigate` with `--strategy ddmin` for plain, and with `--model-decides answer` or
  `--model-decides replays` for one-shot and general. Each is a policy with a digest of its own.
- **The 1.5B is not an arm.** It has had no supported mechanism on the incidents it was asked about under policies 2 to
  6, so it would add hours and no information about the question.

### What the existing tool can be compared on

detect-test-pollution names a polluter and no state, so it cannot score on the primary endpoint, and it is not listed
there. It is compared on the polluter alone: the tool's answer becomes a pair, and the pair is checked like any other
order witness. Version 1.2.0 needs Python 3.8 and 1.1.1 needs 3.7, so it can run on at most 19 of the 24 positives. The
5 on Python 3.6 are reported as not compatible, and its rate is given both over all 24 and over those it can run on.
flakehound and flake-doctor need newer versions than any incident in the set has.

### How the existing tool runs (2026-12-21)

`ow existing-tool` runs it once per incident, in a container like a replay's: the same image, limits and mounts, and no
network.

- **The command is the documented one:** `detect-test-pollution --failing-test V --testids-file FILE`. The file holds
  the captured order, so the tool starts from the same order as every other arm. It runs the entry point that the
  installed script runs. `python -m` would not work, because the tool names its own module as a pytest plugin, and
  under `-m` that name is `__main__`.
- **The release is the newest one that declares the guest's Python:** 1.2.0 from 3.8, 1.1.1 on 3.7. The wheel's digest
  and its module's are checked before anything runs. Neither is committed.
- **Every pytest it starts gets our runner's options,** through `PYTEST_ADDOPTS`: the same root directory, no cache
  and the incident's disabled plugins. Without the root, node IDs could differ from the captured ones. Without the
  cache setting, pytest would try to write to the read-only source.
- **The whole run may take 360 s,** the time of 24 replays of 15 s each. The tool runs its pytests one after another in
  one container, as it would on a developer's machine, so state on disk can carry from one of its runs to the next.
- **A report keeps only the tool's own progress lines,** the type of any error it ended with, and the pytest runs it
  started. Nothing the project's tests printed is kept.
- **It counts any failure of the victim as the target failure,** and never checks a complement. So a named polluter is
  only a candidate until `ow witness` establishes the pair.

### What must be true before the run is declared

Each arm is built and checked on development incidents only. The frozen version of an arm is the digest of its policy,
which a job already records: the version, the search, the model, the prompts and the budget. The declaration then names
those digests, the order of arms for each incident, the seeds, the margin and the analysis.

## Consequences

- **The main comparison is adaptive against the better of fixed and plain.** Which of those two is better is decided on
  development incidents, before the declaration.
- If fixed and plain verify the same causes, the static reading buys replays and not answers, and the report must say
  so.
- The adaptive arm can differ from the fixed one only where a polluter leaves more than one handle. On the 32 incidents
  of policy 4's development run that was 8, so a small set can easily show no difference at all.
- Three arms load the 7B, which slows the replays on this machine. The order of arms is therefore shuffled for each
  incident, and timeouts are reported per arm.

## Result: fixed is the comparator

Dated 2026-12-20. In the [declared run](../../results/job-loop-plain/README.md) on 37 development incidents, fixed and
plain verified the same 11 mechanisms, with 283 replays against 326. By the rule declared before it, the adaptive arm is
compared with **fixed**. Plain still runs on the locked set.

## Alternatives considered

- **Leave plain without any handles,** since a purely mechanical search knows none. Then it could never claim a
  mechanism, and beating it would show nothing.
- **Give plain the fixed policy's attribution.** Then both arms would restore nearly the same handles, and the static
  reading's value would be hidden.
- **Use flakehound's results from newer projects instead.** The incidents would differ, so the arms would not be paired.

## Amendment, 2026-12-21: no model beside a replay

The three arms that ask the 7B load it for each decision and unload it before every replay
([ADR 0026](0026-model-unloaded-during-replays.md), [#127](https://github.com/professor3333/OrderWitness/issues/127)).
The consequence above, that a loaded 7B slows the replays, is then removed rather than only reported. The order of arms
stays shuffled for each incident, and timeouts are still reported per arm.
