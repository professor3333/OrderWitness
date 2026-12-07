# Reproduction runs

Each file is the `summary.json` that `make reproduce` writes ([guide](../../docs/operations/second-machine.md)): the
machine's operating system, architecture, Python and container engine versions, and every published bundle's
outcome.

| Run | Machine | Bundles reproduced | Independent of the original |
|:--|:--|:--:|:--|
| [`2026-12-06-development-machine.json`](2026-12-06-development-machine.json) | macOS, arm64, engine 29.8.2 | **4 of 4** | no: same machine, fresh download and rebuild |

[ACTUAL RESULT, 2026-12-06] The development machine rehearsed the full procedure from empty workspaces: it
downloaded and verified both upstream sources, rebuilt both guest images and reproduced all four signed verdicts,
the two mechanisms and the two partial verdicts, in about two minutes. It is a dress rehearsal, not independent
reproduction: it ran on the machine that produced the verdicts. **A second, clean machine is still to be run**, and
its summary will be added here. Without a second computer, the hand-started GitHub-hosted runner
([ADR 0010](../../docs/decisions/0010-hosted-reproduction-runner.md)) provides one.
