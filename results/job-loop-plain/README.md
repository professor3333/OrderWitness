# The plain search against the fixed policy

[ACTUAL RESULT, 2026-12-20, development incidents] Two ways to run `ow investigate` without a model
([ADR 0025](../../docs/decisions/0025-comparison-arms.md)), on the same 37 incidents. **Fixed** is the product's default:
a static reading of the code ranks the tests and the state they write. **Plain** (`--strategy ddmin`) has the same tools
and handles and is not told what the reading found. The expected outcomes and the rule for choosing between the arms were
committed in [`DECLARED.md`](DECLARED.md) at `3e44a4f` and pushed before any job ran. The 74 jobs ran at that commit.

**Both arms find the same 11 supported mechanisms. Fixed needs 13% fewer replays, so by the declared rule it is the
method the model is compared with** on the [locked set](../../benchmark/locked/README.md).

| | Fixed | Plain |
|:--|--:|--:|
| Mechanisms the verifier supports | 11 | 11 |
| Mechanism claims it does not support | 1 | 1 |
| Order witnesses | 25 | 25 |
| Jobs closed without a claim | 0 | 0 |
| Replays | **283** | **326** |
| of those, narrowing to the polluter | 140 | 175 |
| of those, restoring a handle | 32 | 40 |

The other 111 replays are the same in both arms: the victim alone, the captured order and one observing replay per job.

## Against the declaration

| Expected | Result |
|:--|:--|
| 1. The same 11 supported mechanisms in both arms | **Held.** |
| 2. On ljson, each arm claims a handle the verifier does not support | **Held:** `test.test_ljson_disk:data` for fixed, `test.data:data` for plain. |
| 3. An order witness on the other 25 | **Held,** in both arms. |
| 4. The same polluter in both arms, except on pydbvolve | **Held.** The plain search's other test there is also [a confirmed polluter](../search-heldout/README.md). |
| 5. 283 replays for fixed and 326 for plain | **Held exactly.** No replay timed out. |

Nothing that would have changed the plan happened. Fixed made policy 4's claims again on every incident. The one
difference is sporco, which timed out in policy 4's held-out run and ends with an order witness here.

## What this shows, and what it does not

- **On these incidents the static reading saves replays and finds nothing more.** Plain needed more replays on 13
  incidents, up to 7 more on vcdriver. Fixed needed one more on coinbase, where the reading follows a decoy.
- **The exact agreement is not a strong test.** The declared numbers came from records of the same incidents, so the run
  shows that the new code does what those records imply. It is not evidence about other projects.
- **Both arms start from the same handles.** The environment keys come from reading what the tests write, and the
  attributes from an observing replay. A search with no handles at all could claim no mechanism.
- **No verdict was asked for.** Every mechanism claim is on a pair, handle, image and source tree that an earlier signed
  verdict covers.

## The machine

One Apple M1 with 8 GB of memory. The two arms of an incident ran one after the other, in an order drawn before the run,
each after one `ow collect` on its image.

- **Five jobs were lost because the laptop's lid was closed:** plain on webssh, and both arms on sporco and PyJsonFriendly.
  The host slept for longer than a job's five-minute lease, so the ledger refused the late result. Each was rerun once in
  a fresh ledger, as declared. `lost.json` has the first attempts, and `jobs.json` marks the reruns.
- **Fewer replays did not mean less time in this run.** The replays took 277 s in all for fixed and 263 s for plain. Two
  incidents account for that: on authnzerver and policyuniverse both arms ran the same number of replays, and fixed took
  35 s longer, once just as the host went to sleep and once at a load of 47. On the 28 other incidents where the load
  stayed below 8 for both arms, fixed took 183 s and plain 201 s. That split was made after seeing the times, so it
  explains the total and does not replace it.
- **Whole-job times are not comparable between the arms.** Some include time the host was asleep, and the load average
  before a job ranged from 3 to 62. The replay counts do not depend on either.

## Files

- `fixed/`, `plain/`: each job's report.
- `jobs.json`: per job, the exit status, start, time, load, power, image, source tree and policy.
- `lost.json`: the five jobs the host's sleep ended, with the attempt each one lost.
