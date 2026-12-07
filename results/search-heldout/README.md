# Ranked search on held-out incidents

[ACTUAL RESULT, 2026-12-06 and 2026-12-07] The incidents from the pre-registered screening
([`../screening/`](../screening/)) were not used to develop ranked search
([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md)). They are its held-out cases. Both strategies ran
in containers on each project's recipe image.

**Across nine held-out incidents from nine repositories: two wins, seven ties, no loss.** Both strategies named the
same polluter every time, and every polluter was then confirmed by a three-trial order witness and is among the
dataset's recorded polluters for that victim. Search never sees those labels.

### First batch (2026-12-06)

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Same polluter |
|:--|:--|:--:|:--:|:--|:--:|
| `wcraas_common-env` | environment variables | 6 replays | **3 replays** | the polluter writes `COTTONTAIL_HOST` (score 3); one other test assigns an imported class attribute (score 1); the score-3 hypothesis held | ✅ |
| `cornice.ext.swagger-spec` | state inside the library | 8 replays | 8 replays | no predecessor writes shared state that a static reading can see, so there were no hypotheses and ranked search fell back to plain narrowing | ✅ |
| `scikit-hep-numpydataset` | library state, scratch-copy workspace | 8 replays | 8 replays | again no visible writes among 13 predecessors: plain narrowing | ✅ |

Both polluters were then confirmed with the three-trial order witness: the victim passes alone 3/3 and fails after
the polluter 3/3 (`*.witness.json`).

### Second batch (2026-12-07)

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--|:--:|:--:|:--|:--|
| `ljson-delete` | a dict shared through a test data module | 8 replays | 8 replays | no visible write: plain narrowing | `test_unique_check` |
| `vcdriver-config` | a module config dict filled from environment variables | 7 replays | **6 replays** | six tests write `vcdriver_*` variables the victim names (score 4); that hypothesis held | `test_virtual_machine_winrm_upload_fail` |
| `easypy-multiexception` | `sys.modules` | 8 replays | 8 replays | no visible write | `test_package[_multithreading_init]` |
| `config-better-xdg-cache` | environment variables | 8 replays | 8 replays | **missed**: the writes are in `setUpClass`, through `configbetter.os.environ` | `TestXDG::test_xdg_data` |
| `chuda-verbose` | the logging registry | 7 replays | 7 replays | no visible write | `test_verbose[argv0]` |
| `django-hug-camelcase` | a class-level shared-state dict | 7 replays | 7 replays | no visible write | `test_camelcased_response_data_ok` |

Two searches named a different polluter from the one the incident was drafted with: vcdriver's order holds several
tests that set the same variables, and any `TestXDG` test triggers that class's setup. Both are recorded polluters
for those victims, and both were witnessed 3/3.

**The config-better miss is a gap in the static reading, not in the method.** Its polluter writes three `XDG_*`
variables in the class's `setUpClass`, which pytest runs before the first test of the class without the test calling
it, and it reaches the environment as `configbetter.os.environ`, through the module under test. The reader follows
only the test function and the helpers it calls, and recognises only `os.environ` itself. Both gaps are fixable.
Fixing them now means these incidents have informed the ranker, so a fair evaluation of the revised ranking needs
incidents it has not seen.

## A partial verdict: one key cannot explain four

The wcraas_common polluter writes four environment variables (`COTTONTAIL_HOST`, `PORT`, `USER` and `PASS`), and the
victim asserts all four defaults, `host` first. A five-arm check of the single handle `env:COTTONTAIL_HOST`
(`wcraas_common-env.verify-host.json`) gave:

| Arm | Result (3 trials each) | Meaning |
|:--|:--|:--|
| alone, pair | pass; target failure at line 20 | the order witness holds |
| restore | a **different** failure, at line 21 | with `host` restored, the victim fails on `port` instead |
| sham | target failure | the restore hook alone rescues nothing |
| transfer | target failure at line 20 | the `host` value alone reproduces this failure in a clean victim |

**Verdict: order witness only, cause left empty.** The `host` value is sufficient to cause the target failure, but
restoring it is not enough to rescue the victim, because three other keys remain polluted. A single-key handle
cannot claim this mechanism, and the verifier correctly declines to.

## How to read this

- **Wins come from visible environment writes.** Where the polluter writes state its own source names, ranking cut
  the replays (3 against 6, 6 against 7). Where the state changes inside library calls (cornice's registry,
  scikit-hep's datasets, ljson's shared dict, easypy's modules, chuda's loggers, django-hug's settings), the static
  reading sees nothing, and ranking costs nothing: without hypotheses it is plain narrowing.
- **Nine cases are not an evaluation.** With the four development cases, ranked search has never cost more than
  plain narrowing, but thirteen incidents cannot support a superiority claim, and the savings are small when the
  captured orders are only 14 tests long. Plain narrowing stays the default. The ties show what the ranking still
  misses: state that changes through calls into the code under test, and setup the reading does not follow.
- **Wall times are not comparable here.** The cornice runs overlapped with CI load on the same machine. Replay
  counts are the measure.
