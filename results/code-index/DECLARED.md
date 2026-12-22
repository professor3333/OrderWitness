# Writer recall of the code index: declared before the run

[PROPOSED, declared 2026-12-22] Stage 2 of [ADR 0029](../../docs/decisions/0029-code-index.md). This file is pushed
before the measurement runs, and is not changed afterwards.

## Question

Given a verified state handle, does `locate` put the polluter's writer among its first five results more often than a
plain text search does?

## Units

The 11 handles verified as `mechanism_supported` on the 37 development incidents, as the fixed arm of the plain-search
comparison claimed them ([records](../job-loop-plain/README.md)):

| Incident | Handle | Polluter |
|:--|:--|:--|
| `chuda-verbose` | `attr:chuda.utils:DEFAULT_LOGGER_CONFIG` | `tests/test_app.py::test_verbose[argv0]` |
| `clashogram-lang` | `env:LANG` | `test_everything.py::MessageFactoryTestCase::test_format_time_fa` |
| `config-better-xdg-cache` | `env:XDG_CACHE_HOME` | `tests/test___init__.py::TestXDG::test_xdg_data` |
| `crom-auto-id` | `attr:cromulent.model:factory.auto_id_type` | `tests/test_model.py::TestAutoIdentifiers::test_bad_autoid` |
| `django-hug-camelcase` | `attr:djhug.settings:Settings._Settings__shared_state` | `tests/test_settings.py::test_camelcased_response_data_ok` |
| `engfmt-constants` | `attr:engfmt:Spacer` | `test_text_processing.py::test_text_processing` |
| `identixone-version` | `env:IDENTIXONE_VERSION` | `tests/api/test_api_client.py::TestAPIClient::test_version_get_from_environ` |
| `parse_it-envvar` | `env:TEST_ENV` | `test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case` |
| `policyuniverse-expand` | `attr:policyuniverse.tests.test_expander_minimizer:EXPANDED_POLICY_1` | `policyuniverse/tests/test_expander_minimizer.py::TestMethods::test_expand_minimize_over_policies_1` |
| `pyMeterBus-debug` | `attr:meterbus.globals:g.debug` | `tests/test_globals.py::TestSequenceFunctions::test_debug_set_true` |
| `terrascan-failures` | `attr:terrascan.terrascan:jsonOutput` | `tests/test_terrascan.py::test_fail` |

Each tree is the incident's workspace. Its tree digest must equal the `source_tree` the job recorded; a unit whose
tree differs is left out and reported.

## What is measured

- **The query** is the handle's name: the key for `env:KEY`, and the qualname for `attr:MODULE:QUALNAME` (`g.debug`,
  for example).
- **The index arm** is `locate` with kind `writer`, as built at the commit this file is pushed with: its first five
  results.
- **The text arm** is every definition in the same index whose source lines contain the query, ignoring case, in
  path order and then line order: its first five.
- **A hit** is a result whose definition is one the static reading reads for the polluter: the polluter's test
  function or method (its node ID without parameters); a setup that runs before it without being called (the
  module's, then its class's or a base class's); or a function of its module, or a method of its class or a base
  class reached through `self` or `cls`, that it calls by name.
- **Recall@5** for each arm is its hits out of the units. For each unit, the rank of the first hit, or none.
- **Also recorded**, for the 35 distinct trees of the 37 development incidents: the time to build the index (one cold
  build each), the files, the files with no entries and why, and the definitions.

Only identifiers are published: paths, qualnames, line ranges, blob digests, ranks and edges. No source text.

## Expected

- The index finds the writer for the four environment keys, which the polluter or its class's setup writes by a
  literal name, and for crom, whose polluter's attribute write the static reading already sees. It misses django-hug,
  terrascan and pyMeterBus, whose polluters change the attribute inside a library call. No expectation is declared
  for chuda, engfmt or policyuniverse.
- The text search misses at least parse_it and clashogram, where short keys (`TEST_ENV`, `LANG`) are inside many
  longer names ahead of the polluter.

## Decision rule

ADR 0029 goes on to stage 3 only if the index arm has more hits than the text arm. A tie or fewer ends the work at
stage 2, with the index and its tools kept but not offered to a model.

## Disclosed beforehand

While the index was being built, it was run on the parse_it and config-better trees, and the facts it found for their
definitions were seen: the literal `TEST_ENV` writes in parse_it's tests, and the setups in config-better's test
classes that write the XDG keys. No query was run, and no other tree was indexed.
