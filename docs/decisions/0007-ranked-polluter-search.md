# ADR 0007: Ranked search tests static suspects first and stays opt-in until evaluated

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Order-preserving delta debugging (ADR 0004) treats every predecessor alike. On four real incidents of 14 tests it
needed 7 or 8 replays, although in each case a single earlier test visibly wrote the shared state the victim
depends on. The blueprint's first improvement is a ranked baseline (D1): rank candidates by direct state-key
matches first, then weaker signals, and spend replays on the strongest suspects. Any such policy has to beat plain
narrowing at the same budget, and has to cost little when the ranking is wrong.

## Decision

**A static reading of the source ranks the predecessors.** `SourceReader` parses test files with `ast` and never
imports or runs them. It records, per test:
- environment writes with a literal key;
- environment changes through a computed key or a bulk operation;
- assignments to attributes or items of imported objects;
- writes to the test module's own globals;
- the same writes found one hop into helpers the test calls, and in inherited methods.

Writes restored by `patch.dict(os.environ)` are ignored, and so are local names that shadow imports. Only key names,
targets and line numbers are kept, never values.

`rank_predecessors` turns these into scores, in the blueprint's order:

| Score | Signal |
|:--:|:--|
| 4 | writes an environment variable whose name the victim's source names |
| 3 | writes a literal environment variable |
| 2 | changes the environment through a computed key or a bulk operation |
| 1 | assigns an attribute of something imported, or a module global |
| 0 | nothing found, or the test could not be read (with the reason) |

**Ranked search tests hypotheses before narrowing.** After the two opening probes:
1. For each tier, strongest first, the predecessors at or above it form a suspect set, kept in captured order.
2. Each distinct set smaller than the whole prefix is one **hypothesis**, tested with one replay from the same budget.
3. The first hypothesis that holds becomes the search space, and narrowing makes it 1-minimal.
4. If none holds, the whole prefix is narrowed as before. Every outcome already observed is reused, so nothing is
   paid for twice.

Each hypothesis is recorded with its tier, suspects, probe and whether it held, so a report shows the failed
prediction that changed the next probe.

**Plain narrowing stays the default.** `ow search --strategy ranked` selects ranking. It becomes the default only
after it beats plain narrowing on incidents it was not developed on.

## Evidence

[ACTUAL RESULT, 2026-12-05] On the four reconstructed incidents, in containers:

| Incident | Plain narrowing | Ranked | Hypothesis that held |
|:--|:--:|:--:|:--|
| parse_it, `TEST_ENV` | 7 replays, 4.3 s | **3 replays, 2.3 s** | score 4: the victim names `TEST_ENV` |
| identixone-python, version | 8, 4.0 s | **3, 1.8 s** | score 3: a literal key |
| identixone-python, token | 8, 3.8 s | **3, 2.0 s** | score 3, ahead of a computed-key decoy at score 2 |
| identixone-python, environment helper | 7, 3.3 s | **3, 1.5 s** | score 2: a computed key |

Both strategies named the same polluter every time. On a fixture built to mislead the ranking, the result was the
one the design intends: a decoy writes the very key the victim names but cleans up, and the real polluter acts
through another module. The failed hypothesis cost exactly one extra replay before the fallback found the real
polluter.

### Held-out update, 2026-12-06

The pre-registered screening batch (ADR 0008) produced the first incidents that ranked search was not developed on:

| Incident | Plain narrowing | Ranked | What the ranking saw |
|:--|:--:|:--:|:--|
| wcraas_common, environment variables | 6 replays | **3** | a literal environment write (score 3); that hypothesis held |
| cornice.ext.swagger, library state | 8 | 8 | no visible writes, so no hypotheses: plain narrowing |
| scikit-hep, library state | 8 | 8 | no visible writes: plain narrowing |

One win and two ties. Across all seven incidents ranked search has never cost more than plain narrowing, but five
repositories cannot support a superiority claim. The ties show the next gap: state changed through calls into the
code under test, which a reading of the test's own source cannot see. Plain narrowing stays the default
([`results/search-heldout/`](../../results/search-heldout/)).

### Held-out update, 2026-12-07

Six more held-out incidents, from the second screening batch: one win (vcdriver, 6 replays against 7, from visible
`vcdriver_*` writes) and five ties. Across nine held-out incidents: two wins, seven ties, no loss. Four of the ties
are library or module state. The fifth, config-better, is a miss in the reading itself: its polluter writes three
`XDG_*` variables in `setUpClass`, through `configbetter.os.environ`.

## Amendment, 2026-12-07: read implicit setup and `pkg.os.environ`

The reader now also reads the setup that runs before a test without the test calling it: the module's
`setUpModule` or `setup_module`, and the class's (or an inherited) `setUpClass`, `setup_class`, `setUp`,
`setup_method` and `setup`. Their writes are labelled with the setup's name. It also recognises the environment
reached through an imported module that imported `os` (`pkg.os.environ`, `pkg.os.putenv`). A class's setup counts
for every test in the class, although `setUpClass` runs only before the first; the findings stay hints for ordering
suspects.

**The nine held-out incidents informed this change, so they are development cases from now on.** Their results above
stay as measured. An evaluation of the revised reading needs incidents it has not seen, from the screening ledger's
next positions.

## Consequences

- When a predecessor visibly writes the state, confirming it takes three replays: the captured order, the victim
  alone, and the suspect before the victim. A wrong ranking costs at most one replay per distinct tier, four at
  most.
- **These four incidents favour ranking.** They were selected for environment-variable mechanisms, which the ranking
  looks for first, and each has one obvious writer among unrelated tests. They are disclosed development cases with
  HIGH contamination grades, not a held-out evaluation. That is why plain narrowing remains the default.
- **What static reading cannot see:** fixtures and `conftest.py`, imports resolved at run time, writes more than one
  call away, and state changed inside the code under test. Those tests score 0 and are found only by the fallback.
  Implicit setup methods are read since the 2026-12-07 amendment.
- **Not yet implemented** from the blueprint's D1: runtime-aware splits (no per-test runtimes are recorded yet),
  lexical overlap between test names, fixture links, and ranking from history.

## Alternatives considered

- **Test the single top-ranked test as a pair, then the next.** Rejected: one replay per candidate degrades to one
  test at a time when the ranking is flat. A tier set costs one replay whatever its size, and narrowing inside it
  is logarithmic.
- **Reorder the prefix by rank before narrowing.** Rejected: reordering would change the very order whose effect is
  under test. Suspect sets are subsequences, so captured order is always preserved.
- **Make ranked the default now.** Rejected for the reasons above. The blueprint requires a policy to win on cases
  it was not tuned on before it becomes the default.
- **Let a model choose the hypotheses.** Out of scope: a model-driven policy must first beat this deterministic one
  at the same budget.
