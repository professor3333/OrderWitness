# Ranked search on held-out incidents

[ACTUAL RESULT, 2026-12-06] The incidents from the pre-registered screening batch
([`../screening/`](../screening/)) were not used to develop ranked search
([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md)). They are its first held-out cases. Both
strategies ran in containers on each project's recipe image.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Same polluter |
|:--|:--|:--:|:--:|:--|:--:|
| `wcraas_common-env` | environment variables | 6 replays | **3 replays** | the polluter writes `COTTONTAIL_HOST` (score 3); one other test assigns an imported class attribute (score 1); the score-3 hypothesis held | ✅ |
| `cornice.ext.swagger-spec` | state inside the library | 8 replays | 8 replays | no predecessor writes shared state that a static reading can see, so there were no hypotheses and ranked search fell back to plain narrowing | ✅ |
| `scikit-hep-numpydataset` | library state, scratch-copy workspace | 8 replays | 8 replays | again no visible writes among 13 predecessors: plain narrowing | ✅ |

Both polluters were then confirmed with the three-trial order witness: the victim passes alone 3/3 and fails after
the polluter 3/3 (`*.witness.json`).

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

- **One win, two ties, no loss.** Where the polluter writes state its own source names, ranking cut the replays in
  half. Where the state changes inside library calls (cornice's registry, scikit-hep's datasets), the static reading
  sees nothing, and ranking costs nothing: without hypotheses it is plain narrowing.
- **Three cases are not an evaluation.** With the four development cases, ranked search has never cost more than
  plain narrowing, but seven incidents from five repositories cannot support a superiority claim. Plain narrowing
  stays the default. The two ties show what the ranking still misses: state that changes through calls into the code
  under test.
- **Wall times are not comparable here.** The cornice runs overlapped with CI load on the same machine. Replay
  counts are the measure.
