# ADR 0029: A code index for `locate` and `read`

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0013](0013-typed-tool-actions.md) (the tool actions) and
  [ADR 0007](0007-ranked-polluter-search.md) (the static reading)

## Context

The blueprint gives a model four tools. ADR 0013 typed all four and gave `probe` and `evidence` handlers; `locate`
and `read` were left for a code index, and the roadmap still lists that index as milestone 2's open item. Until it
exists a model can name tests and state handles but never look at code. The blueprint asks for:

- **`locate`:** `{query, kind, limit}` returns ranked span IDs, node IDs, edge types and a truncation flag, from the
  index alone, stable for an identical digest, with a limit of 1 to 20. Its errors are `BAD_QUERY` and `NO_INDEX`.
- **`read`:** `{span_id, offset, lines}` returns numbered text, the blob digest and a next cursor, for issued spans
  only and at most 100 lines. Secrets, generated paths and links escaping the tree are denied. Its errors are `STALE`
  and `DENIED`.
- **The index:** tests, `conftest.py` files and project modules parsed with `ast`, storing each definition's blob
  hash, qualname and line interval, with test-to-fixture links, imports and literal environment-key reads and
  writes. It is keyed by tree and parser version. Static edges stay *candidates*. There is no vector store unless
  one improves both retrieval and task outcome.

## Decision

**Build the index from the job's pinned tree, in memory, once per job.**

- **Files.** Every regular `.py` file in the tree, found the way the tree digest finds files: links are skipped, so
  nothing indexed can lead outside the tree. Skipped as generated or vendored: version-control, environment, build,
  cache and package directories (`.git`, `.tox`, `.venv`, `venv`, `build`, `dist`, `*.egg-info`, `__pycache__`,
  `site-packages`, `node_modules` and the like). Files over 2 MiB are skipped, as the static reading skips them.
- **Parsing.** Each file is parsed by the controller's `ast` and never imported or run. A file that does not parse
  is listed as unsupported, with no entries; nothing is guessed from it.
- **Entries.** One per class, function and method, including nested ones, with its path, the file's SHA-256 (the
  blob), its qualname, its kind (`test`, `fixture`, `setup`, `class` or `function`) and its lines, decorators
  included. Facts come from the existing static reading: environment keys written by literal name, attributes of
  imported names written, and now environment keys read by literal name. A test is a function or method named
  `test*` in a file named like a pytest test file. A fixture is decorated with `fixture`. Setup is one of the
  implicit setup names the static reading already follows. Each entry also lists the identifier-like string literals
  it mentions, such as a key it passes to a helper that reads it.
- **Key.** The index records the tree digest, its own version and the parser's Python version. The same tree gives
  the same entries in the same order.

**`locate` matches its query against the index; it never runs it.**

- `writer` and `reader` look for definitions whose literal facts name the query: an exact key or attribute first,
  then one that contains the query, ignoring case. A `writer` query then takes definitions that only mention the name,
  such as a helper's caller; that edge is reported as `mentions` and is the weakest.
- `test`, `fixture` and `symbol` look at qualnames: the last name equal to the query first, then a qualname that ends
  with it, then one that contains it.
- Ties are broken by path, then line. A result is issued a span handle. A test result also carries its test handle
  when the test is in the job's captured order, and every result says which edge matched. More matches than the limit
  set the truncation flag.
- A query that is blank, or holds a control character, is `BAD_QUERY`. A tree in which no Python file parsed is
  `NO_INDEX`.

**`read` shows an issued span's lines, after checking the file.**

- The file is hashed again before it is read. If its digest is not the span's blob, the answer is `STALE`.
- A path that is not a regular file inside the tree, or that looks like a secret (see the amendment below) or a
  name such as `.env`, `*.pem` or `*.key`, is `DENIED`. So is a path in a skipped directory.
- The answer is at most 100 numbered lines from `start + offset`, never past the span's end, with the blob digest and
  the offset to read next when the span goes on. The registry's 8 KiB cap still applies.

**Both are paid for as reads.** Each call is one tool call, reserved, dispatched and committed with the digest of its
answer through the ledger's metered reads, as `evidence` is. A job replayed from its ledger answers again from the
same tree, and the digest must match. Everything a call could be refused for (`BAD_QUERY`, `NO_INDEX`, `STALE`,
`DENIED`) is checked before it is paid, as the registry's own refusals are, so a replayed job gives the same refusal
without touching the ledger.

**Source text reaches the model and nothing else.** An answer is shown in the model's next prompt and never written
to `results/`. Published records carry span identifiers only: path, qualname, lines and blob digest. Third-party
source is never committed (invariant 17).

## Stages

1. **The index and both handlers**, tested on our own fixture projects: denial, staleness, truncation, ranking and
   determinism.
2. **A measurement on the development incidents**, identifiers only, before any model sees the tools: the build time,
   unsupported files, and whether `locate` puts the polluter's writer among the first five for each verified handle
   (writer recall@5). The comparison is a plain text search: definitions whose source contains the query, in path
   order. What counts as the writer, and every query, is declared before the measurement runs.
3. **Offering the tools to a model**, as a new policy version measured on development incidents. Policy 6 stays
   frozen for the locked comparison (ADR 0025), so the tools do not reach that comparison's model arms.

The work stops after stage 2 if the index does not find the writer more often than the text search does.

## Alternatives considered

- **A persistent index in SQLite.** Deferred. The development trees are small, and stage 2 measures the build time
  before a cache is worth its invalidation rules.
- **Embeddings and a vector store.** Rejected by default, as the blueprint says: the facts that matter here (a key
  name, an attribute target) are literal, and lexical matching is the baseline to beat.
- **Importing the project to find definitions.** Rejected: source is data, and importing runs it.
- **A language server or another parser.** Rejected for now: `ast` reads the Python 3 these projects use with no new
  dependency, and a file it cannot read is reported, not guessed.

## Consequences

- A model can look at code. What it sees is bounded by the 100-line cap, the 8 KiB cap and the job's 48 tool calls.
- The facts are static candidates. A write through a library call, a computed key or a dynamic import is invisible,
  as it is to the static reading (ADR 0007), and ADR 0020's observed attributes stay the way to see those.
- A file the controller's Python cannot parse is not indexed, and the answer says so.

## Amendment, 2026-12-22: secret-looking paths are judged by words

Stage 2 ([results](../../results/code-index/README.md)) found the rule above far too broad. The credential policy's
hints match any part of a name, which suits an environment key: a denied key is only left untested. For files they
refused 91 of the 1,051 files in the development trees, among them all 72 of authnzerver's package (`AUTH`) and
vcdriver's `session.py` (`SESSION`), and hid code a model may need.

A path now looks like a secret only when one of its parts, split into words (at underscores, hyphens, dots and case
changes), names a store of secrets: `secret`, `credential` or `password` (each also plural), `passwd`, `apikey`,
`privatekey` or `accesskey`, or the pairs `private key`, `api key`, `access key`, `access token` and `auth token`. So
`secrets.py`, `db_password.py` and `privateKey.py` are denied, while `auth.py`, `session.py` and `tokens.py` are read
as the code they are. No name rule can find a secret written into an ordinary module. What stops one from going
further is the rest of the design: source goes only to the local model, never into results, and a hosted provider
needs the owner's consent to see source.

The index also stops passing on the parser's `SyntaxWarning`s, such as old projects' invalid escapes.

## Amendment, 2026-12-22: a query spelled as a handle

[ADR 0030](0030-a-model-that-reads-code.md) offers both tools to a model, and its task lists state handles as `env:KEY`
and `attr:MODULE:QUALNAME`. A smoke run showed the 1.5B passing such a handle to `locate` as it was written, which
matched nothing, because the index holds the bare key. A query spelled as a whole handle is now matched by the name it
names: `KEY`, or `QUALNAME`. Any other query matches as before.
