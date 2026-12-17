# The two local models in job policy 4

[ACTUAL RESULT, 2026-12-17, development incidents] `ow investigate` with job policy 4
([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md)) and a pinned local model, on the 32 incidents of
[policy 4's development run](../job-loop-policy4/README.md), whose fixed arm is the comparison. Two arms:
Qwen2.5-Coder-**1.5B**-Instruct and Qwen2.5-Coder-**7B**-Instruct, both Q4_K_M under llama.cpp. A model is asked only
when the witnessed polluter leaves two or more state handles, which happens on 8 of the 32. The expected outcomes were
committed in [`DECLARED.md`](DECLARED.md) at `466c9c9` and pushed before any job ran, and the jobs ran at that commit.
Every incident is graded HIGH for contamination ([benchmark index](../../benchmark/public/README.md)).

**The 7B chose as well as the fixed policy, and no better.** On the three incidents of the 8 where the fixed policy has
a verified mechanism, the 7B claimed the same mechanism on all three, and the 1.5B on none. Neither model reached one
the fixed policy had missed.

| On the 8 incidents that reach a model | Fixed policy | With the 1.5B | With the 7B |
|:--|:--:|:--:|:--:|
| Mechanisms the verifier supports | 3 | 0 | 3 |
| Mechanism claims the verifier refused | 1 | 1 | 0 |
| Restore replays | 22 | 6 | 37 |
| Model decisions | 0 | 21 | 52 |
| Claims the submission gate refused | 0 | 8 | 3 |

**On all 32, the 7B arm ended one mechanism behind the fixed policy: 8 against 9.** The one it lost, parse_it's, never
reached a model. With the 7B loaded on this 8 GB machine, both of parse_it's first replays hit the 15 s limit. The 1.5B
arm ended with 6.

## The 8 incidents

Claim, restore replays, model decisions and whole-command time. A handle in bold is a mechanism claim.

| Incident | Fixed policy | With the 1.5B | With the 7B |
|:--|:--|:--|:--|
| `wcraas_common-env` | order witness; 3 | order witness; 1, 3 decisions; 19 s | order witness; 3, 5 decisions; 373 s |
| `ljson-delete` | **`test.test_ljson_disk:data`**, refused; 1 | **`test.data:data`**, refused; 1, 2 decisions; 26 s | order witness (`no_progress`); 6, 9 decisions; 454 s |
| `vcdriver-config` | order witness; 2 | order witness; 1, 3 decisions; 28 s | order witness; 8, 10 decisions; 288 s |
| `config-better-xdg-cache` | **`XDG_CACHE_HOME`**; 1 | order witness; 1, 3 decisions; 26 s | **`XDG_CACHE_HOME`**; 5, 6 decisions; 178 s |
| `chuda-verbose` | **`chuda.utils:DEFAULT_LOGGER_CONFIG`**; 2 | order witness; 1, 3 decisions; 22 s | **`chuda.utils:DEFAULT_LOGGER_CONFIG`**; 2, 3 decisions; 91 s |
| `epsagon-python-disable` | order witness; 5 | order witness; 0, 2 decisions; 25 s | order witness; 5, 7 decisions; 267 s |
| `terrascan-failures` | **`terrascan.terrascan:jsonOutput`**; 2 | order witness; 0, 2 decisions; 15 s | **`terrascan.terrascan:jsonOutput`**; 2, 3 decisions; 90 s |
| `webssh-maxconn` | order witness; 6 | order witness (`no_progress`); 1, 3 decisions; 25 s | order witness (`no_progress`); 6, 9 decisions; 225 s |

- **The 1.5B tries one handle at most, then claims it.** On all 8 it claimed a mechanism right after its first restore,
  or with no restore at all. Seven of those claims had no rescue behind them, and the submission gate refused each. The
  eighth, on ljson, had one, and the verifier refused it.
- **The 7B tests before it claims.** It went through the polluter's handles one at a time, and on chuda and terrascan it
  claimed as soon as a restore rescued the victim. On three of the four incidents where no restore did, it first
  claimed a mechanism that its own restores had refuted. The gate refused that, and it settled for an order witness. On
  the fourth, webssh, it claimed nothing, and the job froze the order witness.
- **That is also what the fixed policy does, at no model cost.** The fixed policy restores the polluter's handles in a
  set order and stops at the first rescue. The 7B added 15 restore replays and about 21 minutes of inference to reach
  the same three mechanisms.
- **Eight of the 7B's 37 restores could not have rescued anything.** Six on vcdriver and two on config-better were of
  environment keys that only other tests in the order write. The job offers its model every issued key, not only the
  polluter's ([#109](https://github.com/professor3333/OrderWitness/issues/109)). The fixed policy never tries those.

## Against the declaration

1. **The 24 incidents that reach no model: held for the 1.5B, not for the 7B.** The 1.5B arm made the fixed arm's claim
   on all 24. It used one replay fewer on metcli, where the fixed arm had replayed a reference that timed out when its
   host woke. In the 7B arm, parse_it and scikit-hep closed as `not_reproducible` after two timeouts each. That reason
   overstates it, since nothing was checked ([#96](https://github.com/professor3333/OrderWitness/issues/96)). fissa's
   observing replay timed out too, which changed no claim.
2. **wcraas, vcdriver, epsagon and webssh: held.** All four ended as order witnesses in both arms.
3. **No arm verified more than the fixed arm: held.** The exception allowed for, ljson, gave nothing new. The 7B also
   restored the five names the fixed arm had not, and two of them rescue the victim. Both test modules import `data`
   from `test/data.py`, so all three rescuing names are one object. The 7B then asked for the same evidence three times
   instead of claiming, and the job froze the order witness.
4. **The 1.5B verifies fewer than three on the 8: held, at none.** Its first attempt had already shown this (below).

**The verifier refused the 1.5B's new claim.** `attr:test.data:data` on ljson came back `order_witness_only` (seed
2021217695). The alone, pair, restore and sham arms each gave 3/3. In the transfer arm the victim failed 3/3, but
with a different failure from the incident's. Restoring `data` is enough to rescue this victim; `data` alone does not
reproduce the failure. That agrees with an earlier check of the same handle
([attribute handles](../attribute-handles/README.md)). The fixed arm's claim on this incident was refused too, under
another name for the same object. The other mechanism claims of both arms match claims the verifier had already
supported in policy 4's run, on the same pair, handle, image and source tree, so they were not verified again.

## What the 7B costs on this machine

| | Fixed policy | With the 1.5B | With the 7B |
|:--|:--:|:--:|:--:|
| Replays | 247 | 230 | 254 |
| Replays that hit the 15 s limit | 2 | 0 | 7 |
| Time of a completed replay, median / p95 | 1.7 s / 6.2 s | 0.5 s / 2.5 s | 1.7 s / 9.7 s |
| Decision latency, p50 / p95 | | 5.2 s / 6.4 s | 24.2 s / 30.3 s |
| Input / output tokens | | 29,114 / 2,198 | 87,907 / 4,366 |
| Replies the registry accepted | | 13 of 21 | 49 of 52, 4 of them repeats |
| Whole run, 32 jobs | not comparable | 410 s | 3,445 s |

- **Replays were slower with the 7B loaded.** On the same steps, a replay took a median of 2.8 times as long as in the
  1.5B arm. A job's median replay ranged from 0.5 s (config-better) to 10.8 s (wcraas), and parse_it completed none. The
  model's GPU buffers take about 4.7 GiB of the machine's 8 GB ([model smoke](../model-smoke/README.md)), and the
  container engine runs beside it.
- **Swap in use** went from 3,714 to 5,076 MiB over the 1.5B arm, and from 4,980 to 3,445 MiB over the 7B arm.
- **Other work shared the machine.** Containers of an unrelated project ran on the same engine during both arms, and
  some kept restarting. The fixed arm ran on another day, and its host slept during the run, so its times are not a
  baseline for these.
- The timeouts count as results, as declared. They say what this model costs on 8 GB. They say nothing about its
  choices.

## Replay times can change what the 1.5B decides

This check was added after the runs and is not part of the declaration. In its first attempt, the 1.5B restored a
handle on terrascan before claiming it. In the rerun it claimed the same handle at once. The weights, temperature 0 and
seed 0 were the same. What a job shows its model includes how long each replay took, and only that differs between two
fresh runs.

So the prompt of each first decision was rebuilt from the job's ledger and checked against the digest the ledger had
paid for. Each model was then asked again: once with the same prompt, then with only the replay times changed, each by a
random factor between 0.75 and 1.25.

| First decisions on the 8 incidents | Same prompt again | Only the replay times changed |
|:--|:--|:--|
| 1.5B | the same reply, 8 of 8 | another choice in **4 of 80**: terrascan 3 of 10, epsagon 1 of 10 |
| 7B | the same reply, 8 of 8 | the same choice, 40 of 40 |

A fixed seed does not make a fresh run repeatable while the prompt holds a wall-clock reading. The next policy version
should leave it out ([#108](https://github.com/professor3333/OrderWitness/issues/108)). The 7B's 40 of 40 covers first
decisions only, at half the variants.

## The first attempt, and the rerun

The first attempt's 1.5B arm had finished, and its outcomes had been read, when its 7B arm was interrupted and a restart
of the machine cleared the records. Both arms were rerun in full. An
[amendment](DECLARED.md#amendment-2026-12-17-before-the-rerun) was pushed before the rerun began, with what survived of
the first attempt ([`first-attempt.json`](first-attempt.json)).

The rerun gave the same claim and stop reason on all 32 jobs. The model's steps were the same on 7 of the 8 incidents.
On terrascan, the first attempt restored `Rules.rules` before it claimed, and the rerun claimed the same handle with no
restore. The section above explains why.

## Records

- `1.5b/` and `7b/` hold each job's report.
- `jobs.json` holds each job's exit status, time, run ID, image, source tree, policy hash, model and decision times,
  with the code commit, the prompt digests, and the host's swap and power at the start and end of each arm.
- `signed/` holds the ljson candidate and its verdict. `ow check` accepts it with the published
  [verifier key](../signed/verifier.pub).
- `replay-times.json` holds the replay-time check.

The ledgers, receipts, replies and server logs stay local. The command was policy 4's, with `--model` and `--weights`
added, under `caffeinate -i`.
