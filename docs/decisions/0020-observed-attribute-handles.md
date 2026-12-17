# ADR 0020: Attribute handles observed at run time, issued to jobs

- **Status:** Accepted (by the owner, 2026-12-15). All four stages are done: stage 3's stop rule passed, and the
  held-out run of stage 4 verified two mechanisms on five fresh incidents.
- **Date:** 2026-12-15
- **Amends:** [ADR 0011](0011-module-attribute-handles.md), [ADR 0019](0019-restore-order.md)

## Context

A job issues only the environment keys that the static reading finds a suspect writing by name (job policies 2 and 3).
Module-attribute handles (ADR 0011) work in the verifier and back four signed mechanisms: django-hug, terrascan,
pyMeterBus and crom. No job reaches any of them:

- In `results/job-loop-search/` and `results/job-loop-policy3/`, django-hug ends as an order witness.
- In the held-out run ([`results/job-loop-heldout/`](../../results/job-loop-heldout/README.md)), terrascan, pyMeterBus and
  crom do too. One mechanism in 19 is the whole of what the policy explained there.

Issuing attribute handles from the static reading would reach crom alone
([#71](https://github.com/professor3333/OrderWitness/issues/71)). In the other three, the polluter changes the attribute
inside a library call, which the reading does not follow:

| Incident | Signed handle | Where it lives |
|:--|:--|:--|
| django-hug | `attr:djhug.settings:Settings._Settings__shared_state` | a class attribute |
| terrascan | `attr:terrascan.terrascan:jsonOutput` | a module global |
| pyMeterBus | `attr:meterbus.globals:g.debug` | an attribute of a module-level object |
| crom | `attr:cromulent.model:factory.auto_id_type` | an attribute of a module-level object |

So the proposal is to observe, rather than read, which attributes the polluter changed. Two rules from ADR 0011 stand
in the way:
- a curator declares each attribute handle, because a harmless name can hold a secret;
- a model never names one (invariant 6).

The second still holds. The first is what this ADR changes, for jobs.

## Decision

**The recorder can observe attribute changes, on the broker's request.** A new recorder option, set only by the
broker (never by a model, never by an incident):

1. **Which attributes it observes.** At the same point as ADR 0011's snapshot, after collection and before the first
   test, it records the attributes of the project's own modules: modules already in `sys.modules` whose file lies under
   the project root, test modules included. For each module it records:
   - its globals;
   - one level further, the attributes of a class defined in a project module, or of an instance of one.

   Dunder names (`__x__`) are skipped, so module and class machinery is never observed. Only values that are JSON data
   by ADR 0011's exact-type rule are recorded, each at most 64 KiB. Every lookup is static (`inspect.getattr_static`
   and `vars`), so no property, descriptor or `__getattr__` runs, and no project code runs while it observes.
2. **What it reports.** At the intervention boundary (after the polluter's teardown, before the victim's setup), it
   compares the attributes with the snapshot inside the guest. It emits one event: the sorted names of the attributes
   whose value changed or disappeared, as `attr:MODULE:QUALNAME`. The event carries no values, digests or types, only
   names and counts. A digest would leak a low-entropy value such as a flag (invariant 7).
3. **Bounds.**
   - At most 4,096 attributes are recorded, and at most 64 names reported.
   - Each cap that cuts the event short sets a truncation flag.
   - The event also counts attributes skipped as not plain data, and modules imported after the snapshot, which cannot
     be observed.
4. **Credential-like names never leave the guest.** The recorder drops names matching the credential hints before
   emitting. A unit test keeps its list equal to the controller's (`models/incident.py`).

**A job observes once, on its witnessed pair.**
- After the search, the explain step runs one more pair replay of `(P, V)`, with observation on. It is paid like any
  probe.
- If that replay does not reproduce the target failure, the observation is discarded and no attribute handle is
  issued. This is ADR 0011's no-op qualification, applied to the observing instrumentation.
- Otherwise, the broker issues a handle `H<n>` for each observed name that parses as an attribute handle. They come
  after the environment keys, and the observation's receipt is their evidence.

**Restores follow policy 3's order** across all of the polluter's handles: a name the victim's code names first, then
word overlap with the victim's node ID, then issue order. An attribute is restored in place, as ADR 0011 does in the
verifier. A claim still needs the restore to rescue the victim, and the verifier still runs all five arms.

**This makes job policy 4.** A job's identity includes the policy version, so policy 3 jobs are untouched.

## Staged implementation, each stage able to stop the work

1. **Recorder, on fixtures.**
   - Fixture projects whose polluter changes a module global, a class attribute and an object's attribute inside a
     helper the static reading does not follow.
   - A fixture whose values are not plain data, one whose module is imported only after collection, and one with a
     credential-like attribute name.
   - The same tests under Python 3.8 with pytest 4.6 and 6.2, and in the container runner.
   - The time and memory the snapshot adds, measured on the 32 development incidents' images.

   **Stop if** observing changes any pair's outcome, or the snapshot is too slow for the 15 s replay limit.
2. **Broker and job.** The observing replay, issuing, the restore order and the ledger receipts. Unit tests extend the
   scripted job suite.
3. **Development run, declared before it runs.** Policy 4 on the 32 development incidents: the 13 development
   incidents, plus the 19 held-out incidents, which policy 3's run has now shown to the job loop. The declared
   expectations are:
   - the four incidents above become mechanism claims on their signed handles;
   - nothing else changes, except the one extra replay per witnessed pair.

   Every new mechanism is signed by the verifier. **Stop if** fewer than two of the four are reached; then policy 3
   stays the default and observation stays off.
4. **Held-out run.** Fresh incidents from the screening ledger's next positions
   ([#73](https://github.com/professor3333/OrderWitness/issues/73)), declared before the run, as for policy 3.

## Consequences

- **Attribute handles stop being a curator's choice.** The guard against a secret under a harmless name moves from
  the curator's judgment to the boundary that already protects environment values: values never leave the guest, or
  the verifier's memory-only transfer channel. Names leave the guest; values do not.
- **The recorder grows again.** It must stay dependency-free and run on Python 3.6 guests and pytest 4.1 to 6.2.
- **Every witnessed pair costs one more replay,** even when nothing explainable changed. On the 19 held-out incidents
  that would have been 19 replays added to 110.
- **Reach stays limited.** State in loggers, `sys.modules`, closures, caches, C extensions, `__slots__`, values that
  are not plain data, and modules imported after collection stay out of reach. chuda, easypy, cornice.ext.swagger
  and coinbase-commerce-python's registry of classes stay order witnesses.
- **More handles means more restores to choose among,** where a model could help (ADR 0016). That is unmeasured.

## Amendments

- **2026-12-15: stage 1 passed; unloaded modules are counted, not named.** The observation ran on the 32 development
  pairs, three replays plainly and three observed each, at `10f6d83`
  ([`results/attribute-observation/stage-1/`](../../results/attribute-observation/stage-1/)). [ACTUAL RESULT,
  development cases]
  - Observing changed no pair's outcome: 32 of 32 failed with the target failure 3/3 in both arms.
  - The slowest snapshot plus comparison took 0.127 s, and no replay timed out.
  - All four signed handles came back under the exact name that was signed. 10 of the 32 pairs named at least one
    attribute.
  - A first run, at `8e95e69`, found that easypy's polluter removes the package's modules from `sys.modules`, so every
    attribute recorded in them read as changed. An attribute whose module or owner is gone by the boundary is now
    counted in the event's `unreachable` field and not named, since no restore in place could reach it. Point 2 of
    the decision reads with that exception. An attribute deleted from a module that is still loaded is still named.
- **2026-12-15: stage 2, job policy 4.** The broker's probe tool has an `observe` recipe, the pair replayed with the
  observation on. Only the fixed policy asks for it: no job schema offers it to a model, and the job refuses a model
  decision naming it (`BAD_ARGS`) before anything runs. The observation is part of the probe's dispatch key, so the
  plain pair's key, and every key written before, is unchanged. The broker issues the names as handles only when the
  observed replay failed as the target did, and issues them again in the same order when a resumed job reuses the
  receipt. During the search, the job keeps one replay in reserve for the observing replay. A runner that cannot
  observe is refused before anything is reserved, and a replay of a finished job never needs one.
- **2026-12-15: stage 3 passed.** Policy 4 ran on the 32 development incidents at `930fc92`. Its expected outcomes were
  committed and pushed before the first job started
  ([`results/job-loop-policy4/`](../../results/job-loop-policy4/README.md)). [ACTUAL RESULT, development cases]
  - All four signed attribute mechanisms were claimed on their signed handles, and the verifier supported each. The
    stop rule needed two.
  - Every job found policy 3's polluter, and every incident that named no attribute kept policy 3's claim.
  - The consequences above expected chuda to stay an order witness. It did not: restoring
    `attr:chuda.utils:DEFAULT_LOGGER_CONFIG` rescued its victim, and the verifier supported the claim.
  - Verified mechanisms went from 4 to 9 of the 32, and replays from 193 to 247.
  - **Known limit: a handle bound only in a module that the polluter's run never imports cannot pass transfer.**
    ljson's claim, `attr:test.test_ljson_disk:data`, was refused as `order_witness_only`: all three transfer trials
    were invalid (`donor_invalid`), because the donor replays the polluter alone, and so never loads the victim's
    test module.
    - The claim fails closed, so no false mechanism is published.
    - The job cannot tell such a binding from the object's own module: here the same two objects had six names.
    - Letting the donor load the victim's modules would change the verifier, and needs its own decision.
  - Six jobs lost their 5-minute lease while the host slept, and the ledger refused their commits (`STALE`). They were
    rerun as an infrastructure failure, as the declaration allows, and the lost attempts are published.
- **2026-12-16: stage 4, the held-out run.** Policy 4 ran on the five incidents of screening positions 60–69, at
  `d03ff9d`, with no model. Their expected outcomes were committed and pushed before the first job started, and
  nothing but screening and the held-out search had run on them
  ([`results/job-loop-policy4-heldout/`](../../results/job-loop-policy4-heldout/README.md)). [ACTUAL RESULT, held-out
  incidents]
  - Two mechanisms were claimed and verified, each with 15/15 arm outcomes: `attr:engfmt:Spacer`, a module global
    rebound inside the package, and a dict in policyuniverse's test module that the code under test changes in place.
    The static reading names no state in any of the five orders, so policy 3's rule would have explained neither.
  - Two jobs ended as order witnesses; their observing replays named nothing.
  - sporco's job closed inconclusive: both replays of its 14-test captured order hit the 15 s limit, though the
    held-out search had reproduced it minutes before, at 12.8–13.3 s. The job labels this `not_reproducible`, which
    overstates it ([#96](https://github.com/professor3333/OrderWitness/issues/96)).
  - Every polluter the jobs found was the held-out search's, and every replay count was the declared one, except
    sporco's. Five incidents cannot measure a rate. These five are now development cases.
- **2026-12-17: with more handles to choose among, a model did not help.** Policy 4 leaves a choice on 8 of the 32
  development incidents. On those, the pinned 7B made the same three verified mechanism claims as the fixed restore
  order, and the pinned 1.5B made none of them ([results](../../results/job-loop-models/README.md)). [ACTUAL RESULT,
  development cases]

## Alternatives considered

- **Follow library calls in the static reading.** Interprocedural reading of dynamic Python is brittle. It would still
  miss writes made through `setattr`, configuration loaders and decorators.
- **Have a curator declare handles per incident.** This is what the verifier does today. It doesn't scale to new
  incidents, and a job could never explain an incident on its own.
- **Report value digests, or diffs, to the controller.** Rejected: a digest of a flag or a small integer is
  recoverable, and a diff is a value (invariant 7).
- **Observe every loaded module, including libraries.** Rejected for now: it multiplies the snapshot's cost and the
  names leaving the guest. The four signed handles all live in the project's own modules.
