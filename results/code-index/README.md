# The code index: writer recall

Stage 2 of [ADR 0029](../../docs/decisions/0029-code-index.md). [ACTUAL RESULT, development incidents] Measured on
2026-12-22 at `46b9abf`, from a clean worktree, on this repository's M1 Mac (Python 3.12.6). The declaration,
[DECLARED.md](DECLARED.md), was pushed at 03:37:18Z, and the run started at 03:38:36Z.

## Result

**For 5 of the 11 verified handles, `locate` with kind `writer` put the polluter's writer among its first five
results. A plain text search over the same definitions did so for 3.** The decision rule takes ADR 0029 on to stage 3.

| Incident | Query | `locate`: first hit | `locate`: matches | Text: first hit | Text: matches |
|:--|:--|--:|--:|--:|--:|
| `chuda-verbose` | `DEFAULT_LOGGER_CONFIG` | — | 0 | — | 2 |
| `clashogram-lang` | `LANG` | 1 | 4 | — | 7 |
| `config-better-xdg-cache` | `XDG_CACHE_HOME` | 3 | 3 | — | 9 |
| `crom-auto-id` | `factory.auto_id_type` | 2 | 6 | 4 | 8 |
| `django-hug-camelcase` | `Settings._Settings__shared_state` | — | 0 | — | 0 |
| `engfmt-constants` | `Spacer` | — | 1 | — | 8 |
| `identixone-version` | `IDENTIXONE_VERSION` | 1 | 1 | 2 | 2 |
| `parse_it-envvar` | `TEST_ENV` | 3 | 18 | — | 33 |
| `policyuniverse-expand` | `EXPANDED_POLICY_1` | — | 0 | 3 | 3 |
| `pyMeterBus-debug` | `g.debug` | — | 1 | — | 9 |
| `terrascan-failures` | `jsonOutput` | — | 1 | — | 5 |

A dash means no hit in the first five. Matches count every definition an arm returned, not only the first five. The
text search found the writer further down for clashogram (6th), config-better (9th), engfmt (8th), parse_it (19th)
and pyMeterBus (9th).

Both declared expectations held:

- The index found the writer for the four environment keys and for crom, and missed django-hug, terrascan and
  pyMeterBus. It also missed chuda, engfmt and policyuniverse, for which nothing was declared.
- The text search missed parse_it and clashogram. Ahead of the polluter came the class around it and definitions
  that hold the key only inside longer names, such as `LANGUAGE` and `TEST_ENVVAR`.

Eleven units are few, and they were chosen as the handles the fixed policy had already verified. This says the index
can find a writer the policy reached; not how often a writer is found in general.

## The trees

All 35 trees of the 37 development incidents were indexed, and each was the tree its jobs ran on. In total, 1,051
Python files and 9,932 definitions: 2,509 tests, 63 fixtures, 143 setups, 1,370 classes and 5,847 functions. One build
each took 0.065 s at the median and 1.04 s at most (sporco, 180 files), 4.1 s for all 35, with a load average of
about 4 and files most likely already in the operating system's cache.

96 files have no entries:

- 5 do not parse under Python 3.12: four of crom's examples and one of its old utilities.
- **91 were refused because their path looked like a secret, and that rule was too broad.** It reused the handle
  policy's credential hints, which match any part of a name, so `AUTH` refused all 72 files of authnzerver's package,
  and `SESSION` refused `vcdriver/session.py`. The other trees were tokendito (10), identixone-python (4),
  coinbase-commerce-python (2) and easypy (1). None of the 11 units' read sets was in a refused file. The rule is
  changed after this measurement, and the change is recorded in ADR 0029.

## After the name fix

[ACTUAL RESULT, not declared] The same script, run again at `94a64e0`, where secret-looking paths are judged by their
words ([ADR 0029's amendment](../../docs/decisions/0029-code-index.md)). Every unit's result was unchanged: 5 hits for
the index and 3 for the text search, at the same ranks. The trees now have 10,469 definitions instead of 9,932, and 8
files with no entries instead of 96: crom's 5 that do not parse, and 3 of authnzerver's still refused by name
(`actions/apikey.py`, `actions/apikey_nosession.py` and the latter's test). Those three hold code about API keys, not
keys; the rule errs toward refusing them. No parser warning was printed. The records are in
[`after-the-name-fix/`](after-the-name-fix/).

## Seen, not declared

- For engfmt, pyMeterBus and terrascan, the index's only writer result is the library function that makes the write
  (`set_preferences`, `debug` and `terrascan`). The polluter calls it, directly in engfmt and pyMeterBus and through
  the package's `main` in terrascan, and the static reading of the polluter does not follow calls into the library.
  By the declared rule these are misses.
- For config-better, the two results ahead of the polluter's class setup are the setups of two other classes that
  write the same key. The captured order could rank them: only tests that ran before the victim can be its polluter.
- For policyuniverse, the polluter's source names the attribute, but the static reading sees no write to it.

## Files

- [`stage-2/units.json`](stage-2/units.json): each unit's query, the definitions the static reading reads for its
  polluter, and both arms' first five results with their hits.
- [`stage-2/trees.json`](stage-2/trees.json): each tree's digest, build time, files, files with no entries and why, and
  definitions by kind.
- [`stage-2/measure.py`](stage-2/measure.py): the script, run as `uv run --frozen python -I measure.py OUT REPO` from a
  worktree at `46b9abf`. The copy here was reformatted for the linter, its assertions made explicit exits and its
  commands named by full path. Run again the same way, it gave the same units and trees apart from build times.

Only identifiers are published: paths, qualnames, line ranges, kinds, edges and digests. No source text.
