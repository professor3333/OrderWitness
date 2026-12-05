# Ranked polluter search on real incidents

[ACTUAL RESULT, 2026-12-05] `ow search --strategy ranked` on the four reconstructed incidents, each run in
isolated containers on the project's own guest, compared with the plain order-preserving search in
[`../search/`](../search/). See [ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md).

| Incident | Plain narrowing | Ranked | Suspects that held | Same polluter |
|:--|:--:|:--:|:--|:--:|
| `parse_it-envvar` | 7 replays, 4.3 s | **3 replays, 2.3 s** | score 4: writes `TEST_ENV`, which the victim names | ✅ |
| `identixone-version` | 8, 4.0 s | **3, 1.8 s** | score 3: writes `IDENTIXONE_VERSION` | ✅ |
| `identixone-token` | 8, 3.8 s | **3, 2.0 s** | score 3: writes `IDENTIXONE_TOKEN`; a computed-key decoy scored 2 | ✅ |
| `identixone-environ` | 7, 3.3 s | **3, 1.5 s** | score 2: changes the environment through a computed key | ✅ |

Times are the sum of the replays' wall time. Each report holds every probe, the full ranking with its reasons (key
names and line numbers, never values), and the hypotheses that were tested.

## How to read this

- **Development cases only.** These incidents were selected for environment-variable mechanisms, which the ranking
  looks for first, and each has one obvious writer among unrelated tests. They favour ranking, and they are
  disclosed examples graded HIGH contamination. Plain narrowing stays the default until ranking wins on incidents it
  was not developed on.
- **The cost when the ranking is wrong** is measured on a fixture rather than here: a misleading suspect set cost one
  extra replay before the fallback found the real polluter (`tests/integration/probe/test_ranked_search.py`).
- **Search is exploration.** A found polluter still needs the three-trial order witness and the signed verifier
  before it is evidence.
