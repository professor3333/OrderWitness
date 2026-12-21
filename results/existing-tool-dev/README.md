# The existing tool on the development incidents

[ACTUAL RESULT, 2026-12-21, development incidents] detect-test-pollution, the comparison's existing tool
([ADR 0025](../../docs/decisions/0025-comparison-arms.md)), run once by `ow existing-tool` on each of the 37 incidents of
the [plain search check](../job-loop-plain/README.md). When it named a polluter, `ow witness` checked the pair. The
expected outcomes were committed in [`DECLARED.md`](DECLARED.md) at `1b219c5` and pushed at 10:04:52Z. The runs started
at 10:05:01Z, at that commit, from a clean worktree, and ended at 10:11:28Z.

**Every outcome is the declared one. The tool named a polluter on all 25 incidents it could run on, and each is the
fixed policy's polluter.** So the arm is ready for the [locked set](../../benchmark/locked/README.md).

| Outcome | Incidents | Release |
|:--|--:|:--|
| Named a polluter, and `ow witness` established the pair | 25 | 1.2.0 on 17, 1.1.1 on 8 |
| Ended with an error before naming one | 2 | 1.2.0 on metcli, 1.1.1 on l293d |
| Not run: no release declares Python 3.6 | 10 | |

## Against the declaration

| Expected | Result |
|:--|:--|
| 1. Not run on the 10 on Python 3.6 | **Held.** |
| 2. It breaks on l293d (pytest 3.5.0) and metcli (pytest 4.1.1), with `FileNotFoundError` after one pytest run | **Held,** on both. |
| 3. On the other 25 it names a polluter, and `ow witness` establishes the pair | **Held,** 25 of 25. |

On both old pytests, the hook `pytest_terminal_summary` takes no `config`. The plugin that collects the tool's results
asks for it, so it cannot be registered and never writes its results file. The tool then fails to open that file. This is
a limit of the tool, not of the harness: the guests' own pytest has no `config` argument for that hook.

## Cost

- **158 pytest runs on the 25, from 4 to 7 each.** Each count includes the victim alone, the whole order, the steps of
  the bisection and the tool's final check of the pair.
- **The fixed policy needed 165 replays to reach the same 25 pairs** in the plain search check: the same two references
  and its narrowing. The tool needed fewer on 13 incidents, the same on 5 and more on 7.
- **The tool took 140 s in all, a median of 2.4 s and at most 21.5 s,** on sporco. This is not comparable with the time
  of the fixed policy's replays. The tool starts each pytest inside one container, while every replay starts a fresh
  one, and the two ran on different days under different loads. Here the load average was between 5.8 and 9.5.
- `ow witness` took another 161 s for the 25 pairs, 6 replays each.

## What this shows, and what it does not

- **On these incidents, bisecting the captured order by halves finds the polluter as well as the ranked search does,
  for a similar number of runs.** A bisection that never checks a complement can go wrong when a test between the
  polluter and the victim cleans up, or when the victim needs two earlier tests. Neither happened on these orders.
- **The tool finds no state.** On the primary endpoint, a verified mechanism per incident, it scores nothing, so the
  comparison counts it on the polluter alone.
- **These are development incidents.** All 25 pairs were already known, and five of them were in an unpublished trial of
  the same code. This check says that the arm works, not how often it is right on new projects.

## Files

- [`DECLARED.md`](DECLARED.md): what was expected, before the run.
- [`runs.json`](runs.json): one row per incident, with the host's state at the start and the end.
- `tool/`: the tool's reports. Each holds only the tool's own progress lines, never the output of the project's tests.
- `witness/`: the `ow witness` reports.
