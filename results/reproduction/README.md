# Reproduction runs

Each file is the `summary.json` that `make reproduce` writes ([guide](../../docs/operations/second-machine.md)): the
machine's operating system, architecture, Python and container engine versions, and every published bundle's
outcome. From 0.9.0 the hosted run also ends with `ow doctor`, and its checks are filed under the same name in
[`doctor/`](doctor/) ([ADR 0048](../../docs/decisions/0048-doctor.md)).

| Run | Machine | Bundles reproduced | Independent of the original |
|:--|:--|:--:|:--|
| [`2026-12-06-development-machine.json`](2026-12-06-development-machine.json) | macOS, arm64, engine 29.8.2 | **4 of 4** | no: same machine, fresh download and rebuild |
| [`2026-12-07-github-hosted.json`](2026-12-07-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **4 of 4** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-07-github-hosted-2.json`](2026-12-07-github-hosted-2.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **4 of 4** | yes: a fresh GitHub-hosted runner, started by the owner |
| [`2026-12-07-github-hosted-3.json`](2026-12-07-github-hosted-3.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **6 of 6** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-07-github-hosted-4.json`](2026-12-07-github-hosted-4.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **8 of 8** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-08-github-hosted.json`](2026-12-08-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **12 of 12** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-08-github-hosted-2.json`](2026-12-08-github-hosted-2.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **14 of 14** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-12-github-hosted.json`](2026-12-12-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-15-github-hosted.json`](2026-12-15-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-19-github-hosted.json`](2026-12-19-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-21-github-hosted.json`](2026-12-21-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-22-github-hosted.json`](2026-12-22-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-23-github-hosted.json`](2026-12-23-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-23-github-hosted-2.json`](2026-12-23-github-hosted-2.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-23-github-hosted-3.json`](2026-12-23-github-hosted-3.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-24-github-hosted.json`](2026-12-24-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-25-github-hosted.json`](2026-12-25-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-26-github-hosted.json`](2026-12-26-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-28-github-hosted.json`](2026-12-28-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **16 of 16** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-28-github-hosted-2.json`](2026-12-28-github-hosted-2.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **18 of 18** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-29-github-hosted.json`](2026-12-29-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **18 of 18** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2026-12-29-github-hosted-2.json`](2026-12-29-github-hosted-2.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **18 of 18** | yes: a fresh GitHub-hosted runner, started from the owner's account |
| [`2027-01-02-github-hosted.json`](2027-01-02-github-hosted.json) | Linux, x86_64, engine 28.0.4, GitHub runner image `ubuntu24 20261129.29.1` | **18 of 18** | yes: a fresh GitHub-hosted runner, started from the owner's account |

[ACTUAL RESULT, 2026-12-06] The development machine rehearsed the full procedure from empty workspaces: it
downloaded and verified both upstream sources, rebuilt both guest images and reproduced all four signed verdicts,
the two mechanisms and the two partial verdicts, in about two minutes. It is a dress rehearsal, not independent
reproduction: it ran on the machine that produced the verdicts.

[ACTUAL RESULT, 2026-12-07] A fresh GitHub-hosted runner reproduced all four signed verdicts, the two mechanisms and
the two partial verdicts, in about a minute ([run](https://github.com/professor3333/OrderWitness/actions/runs/47739909476),
[ADR 0010](../../docs/decisions/0010-hosted-reproduction-runner.md)). It shared nothing with the development machine
except this repository: a different operating system and architecture, no caches, and images rebuilt from the
recipes. It was the first native amd64 build of the parse_it and identixone-python recipes. The file is the run's
`summary.json`, unchanged; it names the run, the commit and the runner image.

[ACTUAL RESULT, 2026-12-07] A second hosted run, started by the owner at commit `0cfa506`, reproduced all four again
([run](https://github.com/professor3333/OrderWitness/actions/runs/47749045788)). It was the first clean-machine run
after the runner began creating each container before the timed run
([ADR 0002 amendment](../../docs/decisions/0002-container-isolation-for-replays.md#amendments)), so the replays
went through the changed runner.

[ACTUAL RESULT, 2026-12-07] After the config-better bundles were published, a third hosted run at commit `a342605`
reproduced all six signed verdicts, three mechanisms and three partial verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/47754271823)). The earlier runs list four bundles
because only four existed then.

[ACTUAL RESULT, 2026-12-07] After the django-hug bundles were published, a fourth hosted run at commit `4c8b806`
reproduced all eight signed verdicts ([run](https://github.com/professor3333/OrderWitness/actions/runs/47805105721)),
including the first mechanism with a module-attribute handle.

[ACTUAL RESULT, 2026-12-08] After the terrascan and pyMeterBus bundles were published, a fifth hosted run at commit
`81bb9b1` reproduced all twelve signed verdicts, six mechanisms and six partial verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/47984330687)). It includes the two held-out
attribute mechanisms and the first native amd64 replay of the pyMeterBus recipe, which runs under emulation on the
development machine.

[ACTUAL RESULT, 2026-12-08] After the crom bundles were published, a sixth hosted run at commit `16f168b` reproduced
all fourteen signed verdicts, seven mechanisms and seven partial verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/48064812214)).

[ACTUAL RESULT, 2026-12-12] After the clashogram bundles were published, a seventh hosted run at commit `e5798af`
reproduced all sixteen signed verdicts, eight mechanisms and eight partial verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/48926476738)), including the first held-out
mechanism that is an environment variable.

[ACTUAL RESULT, 2026-12-15] An eighth hosted run at commit `9253da2`, the commit tagged `v0.3.0`, reproduced all
sixteen signed verdicts again, eight mechanisms and eight partial verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/49575059954)). It was started by hand before the
tag was pushed, so the release carries evidence that reproduced on a clean machine at its exact commit.

[ACTUAL RESULT, 2026-12-19] A ninth published hosted run, at commit `95903a5`, the commit tagged `v0.4.0`, reproduced the same
sixteen signed verdicts ([run](https://github.com/professor3333/OrderWitness/actions/runs/50438314191)). It was started
by hand after the release was published. No bundle was added in 0.4.0, so this run checks that the released code still
reproduces the published ones.

[ACTUAL RESULT, 2026-12-21] A tenth published hosted run, at commit `0f2b583`, the commit tagged `v0.5.0`, reproduced
the same sixteen signed verdicts ([run](https://github.com/professor3333/OrderWitness/actions/runs/50846557982)). It was
started by hand while the release was being published. No bundle was added in 0.5.0 either.

[ACTUAL RESULT, 2026-12-22] An eleventh published hosted run, at commit `993406c`, the commit tagged `v0.6.0`,
reproduced the same sixteen signed verdicts with `ow 0.6.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51026544575)). It was started by hand right after
the tag, while the release was being published. No bundle was added in 0.6.0, so this run checks that the released
code, whose ledger schema moved from 1 to 6, still reproduces the published ones.

[ACTUAL RESULT, 2026-12-23] A twelfth published hosted run, at commit `ae22f5c`, the commit tagged `v0.7.0`,
reproduced the same sixteen signed verdicts with `ow 0.7.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51248419412)). It was started by hand once `main`
reached that commit, during the release's dry run, and finished four minutes before the tag was pushed. No bundle was
added in 0.7.0, so this run checks that the release adding pull intake and the new security tier still reproduces the
published ones.

[ACTUAL RESULT, 2026-12-23] A thirteenth published hosted run, at commit `d61fc8c`, the commit tagged `v0.8.0`,
reproduced the same sixteen signed verdicts with `ow 0.8.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51291176181)). It was started by hand just after the
tag was pushed and took four minutes. No bundle was added in 0.8.0, so this run checks that the release bounding what a
guest writes to the host, and expiring kept test output, still reproduces the published ones.

[ACTUAL RESULT, 2026-12-23] A fourteenth published hosted run, at commit `f63f530`, the commit tagged `v0.9.0`,
reproduced the same sixteen signed verdicts with `ow 0.9.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51315707584)). It was started just after the release
commit reached `main`, before the tag, and took under five minutes. It is the first published run to end with
`ow doctor` ([record](doctor/2026-12-23-github-hosted-3.json)): nothing failed, and the canary reported all 13 items as
the runner sets them inside the identixone-python image (Python 3.6.15) and the parse_it image (Python 3.8.20). Two
checks warned: the runner's engine runs as root, and the runner has 15.6 GiB of memory, under the blueprint's 16 GiB.
The run checks that the narrowed seccomp profile, released in 0.9.0, still reproduces the published bundles on a clean
machine.

[ACTUAL RESULT, 2026-12-24] A fifteenth published hosted run, at commit `abca062`, the commit tagged `v0.10.0`,
reproduced the same sixteen signed verdicts with `ow 0.10.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51505102559)). It was started just after the release
commit reached `main`, before the tag, and took under four minutes. `ow doctor` found nothing failed
([record](doctor/2026-12-24-github-hosted.json)): the canary again reported all 13 items as the runner sets them in the
identixone-python image (Python 3.6.15) and the parse_it image (Python 3.8.20), and the same two checks warned, the
engine running as root and 15.6 GiB of memory. No bundle was added in 0.10.0, which adds the paired analysis, the
end-to-end suite and documentation, so this run checks that the release still reproduces the published ones.

[ACTUAL RESULT, 2026-12-25] A sixteenth published hosted run, at commit `4307980`, the commit tagged `v0.11.0`,
reproduced the same sixteen signed verdicts with `ow 0.11.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51723221900)). It was started just after the release
commit reached `main`, before the tag, and took under four minutes. `ow doctor` found nothing failed
([record](doctor/2026-12-25-github-hosted.json)): the canary reported all 13 items as the runner sets them in the
identixone-python image (Python 3.6.15) and the parse_it image (Python 3.8.20), and the same two checks warned, the
engine running as root and 15.6 GiB of memory. No bundle was added in 0.11.0, which changes the evidence explorer, the
figures and the documentation, so this run checks that the release still reproduces the published ones.

[ACTUAL RESULT, 2026-12-26] A seventeenth published hosted run, at commit `65b6dcf`, the commit tagged `v0.12.0`,
reproduced the same sixteen signed verdicts with `ow 0.12.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/51899450210)). It was started just after the release
commit reached `main`, before the tag, and took under four minutes. `ow doctor` found nothing failed
([record](doctor/2026-12-26-github-hosted.json)): the canary again reported all 13 items as the runner sets them in the
identixone-python and parse_it images, and the same two checks warned, the engine running as root and 15.6 GiB of
memory. No bundle was added in 0.12.0, which changes the order of the commands' `--help` and the documentation.

[ACTUAL RESULT, 2026-12-28] An eighteenth published hosted run, at commit `948360d`, the commit tagged `v0.13.0`,
reproduced the same sixteen signed verdicts with `ow 0.13.0`
([run](https://github.com/professor3333/OrderWitness/actions/runs/52228640744)). It was started just after the release
commit reached `main`, before the tag, and took under five minutes. `ow doctor` found nothing failed
([record](doctor/2026-12-28-github-hosted.json)), with the same 13 items in both images and the same two warnings. No
bundle was added in 0.13.0. It changed the recorder and how both runners set the import path and command line, and none
of the sixteen incidents asks for either, so the run also shows that they still replay to the same verdicts.

[ACTUAL RESULT, 2026-12-28] A nineteenth published hosted run, at commit `cf924c5`, reproduced **eighteen of eighteen**
signed verdicts ([run](https://github.com/professor3333/OrderWitness/actions/runs/52234226153)). It ran on the branch
that added ColonyScanalyser's two bundles, before they were merged, and took under six minutes. They are the first from a
project whose package lives only under `src/`: the runner built the image from its recipe for x86_64, and the class
counter's claim and its near-miss control each reached the signed verdict again. `ow doctor` found nothing failed
([record](doctor/2026-12-28-github-hosted-2.json)), with the same two warnings.

[ACTUAL RESULT, 2026-12-29] A twentieth published hosted run, with `ow 0.14.0` at the commit tagged `v0.14.0`
(`d9c8f43`) and before the tag, reproduced **eighteen of eighteen** signed verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/52451697289)). `ow doctor` found nothing failed
([record](doctor/2026-12-29-github-hosted.json)), with the same two warnings.

[ACTUAL RESULT, 2026-12-29] A twenty-first published hosted run, with `ow 0.15.0` at the commit tagged `v0.15.0`
(`7be85c0`) and before the tag, reproduced **eighteen of eighteen** signed verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/52565414376)). `ow doctor` found nothing failed
([record](doctor/2026-12-29-github-hosted-2.json)), with the same two warnings.

[ACTUAL RESULT, 2027-01-02] A twenty-second published hosted run, with `ow 0.16.0` at the commit tagged `v0.16.0`
(`bbc8834`) and before the tag, reproduced **eighteen of eighteen** signed verdicts
([run](https://github.com/professor3333/OrderWitness/actions/runs/53264415837)). `ow doctor` found nothing failed
([record](doctor/2027-01-02-github-hosted.json)), with the same two warnings.

One more hosted run is not in the table. At commit `0cfa506`, a run started two minutes before the second one also
reproduced all four bundles ([run](https://github.com/professor3333/OrderWitness/actions/runs/47748815139)). Earlier
versions of this page did not mention it. On 2026-12-23, a run on a pull request's branch, at commit `f05be96`,
reproduced all sixteen before the bounded output directory was merged
([run](https://github.com/professor3333/OrderWitness/actions/runs/51285275984)). It checked a change to the runner
and is not filed; the run at the release commit above includes that change. Another, at commit `3fe5f2e` on the
seccomp profile's branch, reproduced all sixteen under the narrowed profile
([run](https://github.com/professor3333/OrderWitness/actions/runs/51294417615)); its summary is filed with
[that measurement](../guest-seccomp/README.md), not here. A run on the doctor step's branch, at commit `1188582`,
reproduced all sixteen and found nothing failed
([run](https://github.com/professor3333/OrderWitness/actions/runs/51310905099)); it checked the new step before it
was merged and is not filed.

The workflow also runs every Monday. A scheduled run's summary stays a workflow artifact for 90 days; a record is
published here when new bundles are published or a version is released. The first scheduled run, on 2026-12-21, started
at 15:30 UTC, about nine hours after its 06:17 slot (GitHub may delay scheduled runs), and reproduced all sixteen at
commit `29a5950` ([run](https://github.com/professor3333/OrderWitness/actions/runs/50834652452)). It is not filed.

This meets the blueprint's clean-machine gate (three bundles or more, including a partial verdict). It is not an
outside review: the run was started from the owner's account, on the owner's repository, and trusts GitHub's runner
image.
