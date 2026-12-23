# The guests' seccomp profile, measured

[ADR 0046](../../docs/decisions/0046-guest-seccomp-profile.md) narrows the guests' seccomp profile to the engine's
default less fourteen syscalls. It decided that, before the change is merged, every benchmark incident is confirmed
again in containers under the new profile, and every published bundle replays. A trial that failed only under the new
profile would have been a finding, and its syscall would have been put back.

[ACTUAL RESULT, 2026-12-23] **No trial failed because of the profile.** All 76 incidents were confirmed under it, 72 in
the full run and the other 4 when run again one at a time. Every published bundle reproduced under it, on a hosted
runner and on this machine, so the restore, sham and transfer arms ran under it too. Every trial that fell short of its expected outcome did so through time, on a machine that other work had
loaded: a trial hit its 15 s limit, or one timing-dependent failure did not happen.

## How it was run

- **Code:** commit `3fe5f2e`, the first commit at which every container gets the profile, checked out alone in a clean
  worktree. The control ran at `d61fc8c`, the commit tagged `v0.8.0`, where guests still had the engine default.
- **Profile:** `orderwitness/sandbox/guest-seccomp.json`, SHA-256 in the record.
- **This machine:** macOS on arm64, Docker 29.8.2 in OrbStack, guest kernel `7.2.12-orbstack`. The 11 amd64 incidents
  ran under emulation, as they always have here.
- **Confirmation:** `ow confirm` with each incident's own runner settings and seed 301: the victim alone 3 times and
  the captured order 3 times, each in a fresh container with the 15 s replay limit. The full run confirmed two
  incidents at a time, as earlier re-confirmations did. Each recheck waited for the one-minute load average to fall
  below 8, then ran one incident at a time, under the new profile and then the engine default.
- **Load:** other work on the machine, video encoding among it, kept the one-minute load average between 6.1 and 27.7
  at the start of each confirmation in the full run. During the control arm of impedance.py the machine was swapping:
  3,892 pages (about 61 MiB) of memory were free, and 9,247 MiB of swap was in use.

## Results

| What | Profile | Result |
|:--|:--|:--|
| All 76 benchmark incidents, two at a time | guests' | **72 confirmed**. 7 of the 456 trials fell short: 6 hit the 15 s limit, and once plcx's captured order passed |
| The 4 not confirmed, one at a time, load below 8 | guests' | **4 of 4 confirmed**, all 24 trials as expected |
| The same 4, alternating with the above | engine default (control) | 3 of 4 confirmed; impedance.py lost one alone trial to a 19.8 s timeout while the machine was swapping |
| Every published bundle, `make reproduce` on a GitHub-hosted runner (Linux, x86_64, engine 28.0.4) at `3fe5f2e` | guests' | **16 of 16 reproduced** ([run 51294417615](https://github.com/professor3333/OrderWitness/actions/runs/51294417615), [summary](hosted-reproduction.json)) |
| Every published bundle, `make reproduce` on this machine in the `3fe5f2e` worktree, from freshly downloaded sources and rebuilt images | guests' | **16 of 16 reproduced** ([summary](local-reproduction.json)) |
| The locked set's 12 negative controls, drawn again one at a time | guests' | **12 of 12 keep their kind**: 11 drew byte-identical incidents; pyTrnsysType's published incident still passes (below) |
| Boundary probes, in `tests/integration/container/test_boundary.py` | guests' | 19 of 19 hold, and 16 fail without isolation. The new probe's `process_vm_readv` on its own memory gets `EPERM`; under the engine default the same call read 8 bytes |

**The four that fell short** are the slowest or the most timing-dependent incidents:

- HARK's captured order takes about 10 s;
- sporco's takes about 9 s;
- impedance.py runs under emulation;
- plcx's target failure is a `TimeoutError` raised by its own client, and its captured order takes about 5.8 s. A
  failure that depends on time can fail to happen under load, and once it did: the captured order passed in 4.8 s.

Every other trial in every run gave its arm's expected outcome. No trial failed with another signature, a setup error
or a collection error, which is how a refused syscall would show.

## The locked set's controls

The paired comparison on the locked set will run under this profile, so its 12 negative controls were checked again
too, one at a time, at `3fe5f2e`. `ow-curate control`, given the arguments each control qualified with, draws its order
again under the 60 s drafting limit, writes its incident, and replays the victim alone and the order, 3 trials each at
the 15 s trial limit.

- **11 of 12** wrote byte-identical incidents and gave what their kind says: 3 `order_passes`, 4 `fails_alone` and 4
  `other_signature`.
- **pyTrnsysType** drew a different order, as the [locked set's page](../locked-set/README.md) says it does since the
  drafter was fixed in [#123](https://github.com/professor3333/OrderWitness/pull/123): the incident is byte-identical
  to the published [re-draft](../locked-set/redraft/pyTrnsysType.incident.json), whose order keeps `test_cycles`, and
  that order hit the 15 s limit in all 3 replays of both attempts. A re-draft therefore does not test this control. Its
  **published** incident was replayed as it stands instead: the victim passed alone 3 of 3 and its order passed 3 of
  3, under the guests' profile and again under the engine default. It is still an `order_passes` control.

## What this does not show

- A syscall a suite could make in a test that no captured order runs. The profile removes only calls that no Python
  test run needs, which is why it is a deny list. A project that needs one of them would fail its trials in setup or
  with another signature, and ADR 0046 would be amended for it.
- That the engine default is safe enough on its own, or that this profile is. Both share the host's kernel; the
  boundary assumes reviewed repositories ([ADR 0002](../../docs/decisions/0002-container-isolation-for-replays.md)).

## Files

- [`confirmations.json`](confirmations.json): per incident, the recipe, platform, exit status, duration, the load at
  its start and every trial's outcome and wall time, for the full run and both arms of the recheck; then the same for
  each control, and the two replays of pyTrnsysType's published control. It names no path on this machine.
- [`hosted-reproduction.json`](hosted-reproduction.json): the hosted run's `summary.json`, unchanged.
- [`local-reproduction.json`](local-reproduction.json): the local run's `summary.json`, unchanged. The rebuild gave
  the eight bundle images new IDs, so `same_image` is false; `ow-curate inventory --check` then found each rebuilt
  image's inventory the same as its recipe's.
