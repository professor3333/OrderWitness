# Ranked search on held-out incidents

[ACTUAL RESULT, 2026-12-06] The two incidents from the pre-registered screening batch
([`../screening/`](../screening/)) were not used to develop ranked search
([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md)). They are its first held-out cases. Both
strategies ran in containers on each project's recipe image.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Same polluter |
|:--|:--|:--:|:--:|:--|:--:|
| `wcraas_common-env` | environment variables | 6 replays | **3 replays** | the polluter writes `COTTONTAIL_HOST` (score 3); one other test assigns an imported class attribute (score 1); the score-3 hypothesis held | ✅ |
| `cornice.ext.swagger-spec` | state inside the library | 8 replays | 8 replays | no predecessor writes shared state that a static reading can see, so there were no hypotheses and ranked search fell back to plain narrowing | ✅ |

Both polluters were then confirmed with the three-trial order witness: the victim passes alone 3/3 and fails after
the polluter 3/3 (`*.witness.json`).

## How to read this

- **One win, one tie, no loss.** Where the polluter writes state its own source names, ranking cut the replays in
  half. Where the state changes inside library calls (cornice's registry), the static reading sees nothing, and
  ranking costs nothing: without hypotheses it is plain narrowing.
- **Two cases are not an evaluation.** With the four development cases, ranked search has never cost more than plain
  narrowing, but six incidents from four repositories cannot support a superiority claim. Plain narrowing stays the
  default.
- **Wall times are not comparable here.** The cornice runs overlapped with CI load on the same machine. Replay
  counts are the measure.
