# Job policy 6: a mechanism claim only after a rescue

[ACTUAL RESULT, 2026-12-20, development incidents] `ow investigate` with job policy 6
([ADR 0024](../../docs/decisions/0024-claim-only-what-was-rescued.md)), which offers a model a mechanism claim only for
a handle whose restore has rescued the victim in the same job
([#114](https://github.com/professor3333/OrderWitness/issues/114)). The expected outcomes, and what each would decide,
were committed in [`DECLARED.md`](DECLARED.md) at `69c1555` and pushed before any job ran. The 24 jobs ran at that
commit.

**Policy 6 is the one frozen for the paired comparison** on the [locked set](../../benchmark/locked/README.md). The four
declared expectations held, with one job that tested nothing. This is not a new comparison of the models with the fixed
policy: the 8 incidents are development cases, all graded HIGH for contamination
([benchmark index](../../benchmark/public/README.md)).

## Against the declaration

| Expected | Result |
|:--|:--|
| 1. The fixed arm repeats policy 5's on all 8 | **Held.** The same claims, steps, outcomes and replay counts, with no timeout in either run. |
| 2. Every mechanism claim follows a rescue of its handle, and none is refused for lacking one | **Held** in all 50 decisions. |
| 3. The 1.5B uses fewer than 22 decisions | **Held:** 15. |
| 4. The 7B claims its three mechanisms from policy 4 | **Held,** on config-better, chuda and terrascan. |
| 5. No expectation for ljson, or for when a model gives up | The 7B now claims a mechanism on ljson that the verifier does not support. See below. |

**For expectation 2,** [`offers.json`](offers.json) lists what each decision could name. It was made by rebuilding every
prompt and schema from the ledgers, and each rebuilt request matches the digest recorded when the decision was paid for.

## The jobs

Claim, restore replays, model decisions and whole-command time. A handle in bold is a mechanism claim.

| Incident | Fixed policy | With the 1.5B | With the 7B |
|:--|:--|:--|:--|
| `wcraas_common-env` | order witness; 3; 5 s | order witness; 1, 2 decisions; 24 s | order witness; 3, 4 decisions; 387 s |
| `ljson-delete` | **`test.test_ljson_disk:data`**, not supported; 1; 16 s | **`test.data:data`**, not supported; 1, 2 decisions; 51 s | **`test.data:data`**, not supported; 6, 8 decisions; 395 s |
| `vcdriver-config` | order witness; 2; 17 s | order witness; 1, 2 decisions; 33 s | closed, `timed_out`; 0, 0 decisions; 224 s |
| `config-better-xdg-cache` | **`XDG_CACHE_HOME`**; 1; 9 s | order witness; 1, 2 decisions; 22 s | **`XDG_CACHE_HOME`**; 3, 4 decisions; 244 s |
| `chuda-verbose` | **`chuda.utils:DEFAULT_LOGGER_CONFIG`**; 2; 8 s | order witness; 1, 2 decisions; 20 s | **`chuda.utils:DEFAULT_LOGGER_CONFIG`**; 2, 3 decisions; 119 s |
| `epsagon-python-disable` | order witness; 5; 31 s | order witness; 1, 2 decisions; 27 s | order witness; 5, 6 decisions; 236 s |
| `terrascan-failures` | **`terrascan.terrascan:jsonOutput`**; 2; 10 s | order witness; 0, 1 decision; 12 s | **`terrascan.terrascan:jsonOutput`**; 2, 3 decisions; 128 s |
| `webssh-maxconn` | order witness; 6; 16 s | order witness; 1, 2 decisions; 22 s | order witness; 6, 7 decisions; 417 s |

- **No verdict was asked for.** Every mechanism claim is on a pair, handle, image and source tree the verifier had
  already judged in policy 4's runs ([fixed policy](../job-loop-policy4/README.md),
  [models](../job-loop-models/README.md)). It supported the claims on config-better, chuda and terrascan, and refused
  both on ljson as `order_witness_only`.
- **Fewer refused claims says nothing about either model.** The schema removed the choice. What the 1.5B does instead is
  give up: it settled for the order witness after one restore or none on 7 of the 8 incidents, and it still reaches no
  supported mechanism.
- **The 7B makes a claim on ljson that it did not make under policy 4.** There it restored the same six handles, then
  asked for the same receipts until the job ended in `no_progress`. Here it claimed `test.data:data`, the 1.5B's claim.
  The restore does rescue the victim, so the gate admits it, and the verifier does not support it, because the
  transferred value gives a different failure. One job under each policy cannot say whether policy 6 caused this.
- **vcdriver has still not been tested with the 7B** since policy 4. Both replays of its captured order hit the 15 s
  limit, as under policy 5, before the model was asked anything.

## The machine

One Apple M1 with 8 GB of memory. Jobs ran one after another, each after one `ow collect` on its image.

| | Fixed policy | 1.5B | 7B |
|:--|:--:|:--:|:--:|
| Jobs | 8 | 8 | 8 |
| Replays that returned a receipt | 80 | 65 | 81 |
| Of those, replays that hit the 15 s limit | 0 | 0 | 2 |
| Replays lost because a container could not start | 0 | 0 | 1 |
| Decision latency, median | | 5.5 s | 24.4 s |
| Load average before each job | 3.7 to 5.7 | 4.0 to 5.8 | 4.5 to 28.9 |

- **The load rose during the 7B's arm.** It was highest, 28.9, just before the vcdriver job. The declaration says to
  report this and not to rerun a job for it. Containers of an unrelated project ran on the same engine throughout.
- **The power was unplugged at some point in the 7B's arm:** it began on mains power and ended on battery.
- **One replay was lost,** the first of the 7B's arm: the container had not started after 153 seconds, right after the
  model was loaded. The job charged for it, tried its reference again and finished, so it was not rerun. That job could
  not be shown again from its ledger until [#124](https://github.com/professor3333/OrderWitness/issues/124) was fixed,
  after the run. Nothing in the records changed.

## Files

- `fixed/`, `1.5b/`, `7b/`: each job's report.
- `jobs.json`: per job, the exit status, start, time, load, image, source tree, policy and model, and for each decision
  its latency and the digests of its request and reply. Also the prompts' digests, and swap and power at the start and
  end of each arm.
- `offers.json`: what each decision could restore or claim.
