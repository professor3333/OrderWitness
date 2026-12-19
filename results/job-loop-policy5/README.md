# Job policy 5: checking what a job shows and offers its model

[ACTUAL RESULT, 2026-12-19, development incidents] `ow investigate` with job policy 5
([ADR 0022](../../docs/decisions/0022-what-a-job-shows-its-model.md)), which makes two changes to policy 4: a prompt no
longer says how long a replay took ([#108](https://github.com/professor3333/OrderWitness/issues/108)), and a restore or
a mechanism claim may name only a handle the witnessed polluter writes or was seen to change
([#109](https://github.com/professor3333/OrderWitness/issues/109)). The expected outcomes were committed in
[`DECLARED.md`](DECLARED.md) at `10912fa` and pushed before any job ran, and the 22 jobs ran at that commit.

**Both changes do what they say on real incidents.** This is not a new comparison of the models with the fixed policy:
[policy 4's run](../job-loop-models/README.md) made that one, on these same incidents, all graded HIGH for contamination
([benchmark index](../../benchmark/public/README.md)).

## Against the declaration

| Expected | Result |
|:--|:--|
| 1. The fixed arm repeats policy 4's on all 8 | **Held for every claim and replay count, and for every step but one.** One of webssh's replays timed out under policy 4 and passed here. |
| 2. Fresh runs of the 1.5B ask the same things | **Held.** On terrascan and epsagon, all three runs sent the same request at every decision and got the same reply. |
| 3. No restore or claim names a handle the polluter neither writes nor was seen to change | **Held** in every decision made: 36, across four arms. |
| 4. The 7B: at most 2 restores and an order witness on vcdriver; at most 3 restores on config-better | **Held on config-better (3). Not tested on vcdriver:** the job closed as `timed_out` before the model was asked anything. |
| 5. No expectation for the 1.5B's claims, or for the 7B on `XDG_CACHE_HOME` | The 1.5B verified nothing. The 7B claimed `XDG_CACHE_HOME`, as under policy 4. |

**The vcdriver job was not rerun.** With the 7B loaded, both replays of its captured order hit the 15 s limit, and the
declaration counts that as a result. So the 7B has not been seen choosing on vcdriver under policy 5. What the job would
have offered it is known from the 1.5B's arm: the polluter's two handles, and none of the six environment keys that only
other tests write.

**For expectation 3,** [`offers.json`](offers.json) lists what each decision could name. It was made by rebuilding every
prompt and schema from the ledgers. Each rebuilt request matches the digest the ledger recorded when the decision was
paid for, and no prompt holds a replay time.

## The jobs

Claim, restore replays, model decisions and whole-command time. A handle in bold is a mechanism claim.

| Incident | Fixed policy | With the 1.5B | With the 7B |
|:--|:--|:--|:--|
| `wcraas_common-env` | order witness; 3; 5 s | order witness; 1, 3 decisions; 23 s | not run |
| `ljson-delete` | **`test.test_ljson_disk:data`**, refused; 1; 15 s | **`test.data:data`**, refused; 1, 2 decisions; 28 s | not run |
| `vcdriver-config` | order witness; 2; 19 s | order witness; 1, 3 decisions; 32 s | closed, `timed_out`; 0, 0 decisions; 123 s |
| `config-better-xdg-cache` | **`XDG_CACHE_HOME`**; 1; 9 s | order witness; 1, 3 decisions; 32 s | **`XDG_CACHE_HOME`**; 3, 4 decisions; 323 s |
| `chuda-verbose` | **`chuda.utils:DEFAULT_LOGGER_CONFIG`**; 2; 7 s | order witness; 1, 3 decisions; 25 s | not run |
| `epsagon-python-disable` | order witness; 5; 20 s | order witness; 0, 2 decisions; 25 s | not run |
| `terrascan-failures` | **`terrascan.terrascan:jsonOutput`**; 2; 8 s | order witness; 1, 3 decisions; 24 s | not run |
| `webssh-maxconn` | order witness; 6; 11 s | order witness; 1, 3 decisions; 24 s | not run |

The second and third runs of the 1.5B made the first run's choices: one restore and 3 decisions on terrascan, no
restore and 2 decisions on epsagon.

- **No verdict was asked for.** Every mechanism claim here is on a pair, handle, image and source tree the verifier had
  already judged in policy 4's runs ([fixed policy](../job-loop-policy4/README.md),
  [models](../job-loop-models/README.md)). It supported four of those six claims and refused both of ljson's, as
  `order_witness_only`.
- **The 1.5B still claims too early.** On 7 of the 8 incidents it claimed a mechanism with no rescue behind it, and the
  submission gate refused each claim. On terrascan it now restores one handle first. On webssh it now ends with its own
  order-witness claim, where policy 4's job ended in `no_progress`.
- **The 7B on config-better** made 3 restores where it made 5 under policy 4. The two it no longer makes were of keys
  that only other tests write.

## The machine

One Apple M1 with 8 GB of memory, on mains power. Jobs ran one after another, each after one `ow collect` on its image.
Containers of an unrelated project ran on the same engine throughout.

| | Fixed policy | 1.5B, three runs | 7B |
|:--|:--:|:--:|:--:|
| Jobs | 8 | 12 | 2 |
| Replays | 80 | 95 | 17 |
| Replays that hit the 15 s limit | 0 | 0 | 3 |
| Decision latency, median | | 5.0 s, 4.9 s and 4.9 s | 25.5 s |

Two jobs are too few to say how often the 7B causes a timeout. Both of them had at least one, as did 5 of its 32 jobs
under policy 4.

## Files

- `fixed/`, `1.5b/`, `1.5b-2/`, `1.5b-3/`, `7b/`: each job's report.
- `jobs.json`: per job, the exit status, time, image, source tree, policy and model, and for each decision its latency
  and the digests of its request and reply. Also the prompts' digests, and swap and power at the start and end of each
  arm.
- `offers.json`: what each decision could restore or claim.
