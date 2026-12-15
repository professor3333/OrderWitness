# Job policy 3 on held-out incidents

[ACTUAL RESULT, 2026-12-15, held-out incidents] `ow investigate` with job policy 3
([ADR 0019](../../docs/decisions/0019-restore-order.md)), the fixed policy alone with no model, on the 19 incidents of
screening batches 3–6. None was used to develop the job loop or its policies. The incidents, what is reported and
the expected outcomes were committed in [`DECLARED.md`](DECLARED.md) at `5fbc511`, and pushed before any job ran.
The jobs ran at that commit, on each recipe's image and source tree, under the default budget. No incident was
dropped or rerun. Every incident is graded HIGH for contamination, since its pair is public in iPFlakies
([benchmark index](../../benchmark/public/README.md)).

**Both declared expectations held:**
1. **The polluter is the one ranked search found, on 19 of 19.** Every job's references held on the first try, and
   the search narrowed the captured order to one polluter: the polluter in `results/search-heldout/` for that
   incident.
2. **One mechanism claim, on clashogram (`env:LANG`).** The independent verifier replayed it and signed it
   `mechanism_supported`. The other 18 jobs froze the witnessed pair as an order witness.

| Incident | Claim | Same polluter as ranked search | Replays | Time |
|:--|:--|:--:|:--:|:--:|
| `anonapi-factory-sequence` | order witness (`inseparable`) | yes | 8 | 14 s |
| `authnzerver-create-user` | order witness (`inseparable`) | yes | 8 | 21 s |
| `clashogram-lang` | **mechanism** `env:LANG` | yes | 6 | 7 s |
| `coinbase-commerce-python-resource-map` | order witness (`inseparable`) | yes | 9 | 9 s |
| `crom-auto-id` | order witness (`inseparable`) | yes | 6 | 11 s |
| `epsagon-python-disable` | order witness (`inseparable`) | yes | 8 | 26 s |
| `fissa-lowmemory` | order witness (`inseparable`) | yes | 8 | 32 s |
| `knack-parser-error` | order witness (`inseparable`) | yes | 3 | 3 s |
| `limitediterables-sleep` | order witness (`inseparable`) | yes | 2 | 6 s |
| `logx-plain-output` | order witness (`inseparable`) | yes | 6 | 6 s |
| `metcli-met-request` | order witness (`inseparable`) | yes | 3 | 3 s |
| `multiindex-session-fixture` | order witness (`inseparable`) | yes | 5 | 4 s |
| `myr-base-shared-task` | order witness (`inseparable`) | yes | 4 | 7 s |
| `pydbvolve-load-config` | order witness (`inseparable`) | yes | 5 | 5 s |
| `pyMeterBus-debug` | order witness (`inseparable`) | yes | 8 | 10 s |
| `sqs-polling-session` | order witness (`inseparable`) | yes | 5 | 10 s |
| `terrascan-failures` | order witness (`inseparable`) | yes | 4 | 8 s |
| `tokendito-settings` | order witness (`inseparable`) | yes | 7 | 9 s |
| `webssh-maxconn` | order witness (`inseparable`) | yes | 5 | 7 s |

Times are whole commands, measured by the shell. In total: 19 claims (1 mechanism, 18 order witnesses), 110 replays,
0 model decisions, and 198 s, with a median of 8 s per job.

## What it shows

- **Search transfers to held-out incidents.** The job's search found the same polluter as ranked search on every
  incident, and no job ended as an interaction, ran out of replays or lost its references.
- **Explanation does not, yet.** The policy can claim a mechanism only by restoring an environment key that the
  static reading finds the polluter writing by name. Of the 19 polluters, only clashogram's writes one. That is why the
  rate here, 1 mechanism in 19, is lower than on the development incidents, 3 in 13.
- **The restore order of policy 3 never came into play.** No held-out polluter writes two or more keys the job can
  issue. On clashogram, the static reading ranked first a test that writes `LANGUAGE`, a key the victim names, but the
  search showed that test is not the polluter. The polluter, a different test, writes only `LANG`, so its one restore
  was the only choice.
- **Mechanisms the verifier has supported here are out of the policy's reach.** Crom (`cromulent.model:factory.auto_id_type`),
  terrascan (`terrascan.terrascan:jsonOutput`) and pyMeterBus (`meterbus.globals:g.debug`) each have a signed
  attribute mechanism ([results/signed](../signed/)). The jobs ended at an order witness, because a job issues
  environment keys only. And on all but crom, the state changes inside a library call that the static reading does
  not follow ([#71](https://github.com/professor3333/OrderWitness/issues/71)).

## Signed

clashogram's claim was written as a candidate (`ow investigate --candidate`). The independent verifier replayed it with
a seed it drew itself, five arms of three trials each, and signed it ([signed/](signed/)):

| Incident | Seed | Verdict |
|:--|:--:|:--|
| `clashogram-lang` | 2105959198 | mechanism_supported: alone 3/3 pass, pair 3/3 target, restore 3/3 pass, sham 3/3 target, transfer 3/3 target |

`ow check` accepts it with the published [verifier key](../signed/verifier.pub). The verifier ran under the owner's
own account, with its own key but not yet its own operating-system identity
([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Records

- `fixed/` holds each job's report.
- `jobs.json` holds each job's exit status, time, run ID, image, source tree and policy hash, the code commit
  (`5fbc511`) and the prompt digests.
- `signed/` holds clashogram's candidate and verdict.

No model arm ran. The model is asked only when a polluter writes two or more keys, and that never happened here.
