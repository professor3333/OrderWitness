# Ranked search on held-out incidents

[ACTUAL RESULT, 2026-12-06 to 2026-12-08] Incidents from the pre-registered screening
([`../screening/`](../screening/)), each batch held out from ranked search
([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md)) when it ran. Both strategies ran in containers on
each project's recipe image, with the default budget of 24 replays.

**Original ranking, nine held-out incidents from nine repositories: two wins, seven ties, no loss. Revised ranking,
twenty-four fresh incidents from twenty-four more repositories: six wins, seventeen ties, one loss.** Every polluter either strategy named
was confirmed by a three-trial order witness and is among the dataset's recorded polluters for that victim. Search
never sees those labels.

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

### Third batch, after the reader was revised (2026-12-08)

The first nine incidents led to two changes in the static reading: implicit setup (`setUpClass`, `setUp`,
`setup_method`, `setUpModule` and the rest) and `os.environ` reached through an imported package
([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md), amendment). Those nine became development cases.
These six were screened afterwards (positions 20–29), and nothing in the ranking changed after seeing them, so they
are the revised ranking's first held-out cases.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--|:--:|:--:|:--|:--|
| `authnzerver-create-user` | a database engine cached on the process object | 8 replays | 8 replays | no visible write | `test_login` |
| `pydbvolve-load-config` | module functions replaced by an executed configuration file | 7 replays | **5 replays** | two tests assign `pydbvolve` module functions (score 1); that hypothesis held | plain: `test_19_upgrade_downgrade_without_baseline`; ranked: `test_03_run_migration_job_not_serial` |
| `epsagon-python-disable` | module functions rebound by a reload, and an environment variable | 8 replays | 8 replays | one test writes a module global, `CONTEXT_STUB` (score 1); that hypothesis failed, but narrowing later needed the same two-test order and reused its outcome | `test_epsagon_disable_epsagon_and_disable_patch` |
| `terrascan-failures` | a module-level dict | 4 replays | 4 replays | no visible write: the dict changes inside `terrascan.main` | `test_fail` |
| `coinbase-commerce-python-resource-map` | a module-level registry of classes | 8 replays | 9 replays (**loss**) | one test assigns `ok` and `content` on the `mock.MagicMock` class (score 1); that hypothesis failed and cost a replay | `test_register_resource_cls` |
| `pyMeterBus-debug` | a class attribute | 8 replays | 8 replays | no visible write: the flag is set inside `meterbus.debug` | `test_debug_set_true` |

- **The loss is a decoy, not a misreading.** `test_validation_error` really does change shared state: it sets
  properties on the `MagicMock` class itself, which every later mock in the process inherits. The victim depends on
  a different registry, so testing that suspect first was one replay wasted.
- **The win came from a visible write again.** pydbvolve's tests reassign the module's functions directly, which the
  reading sees. The two strategies named different polluters; pydbvolve records forty polluters for this victim,
  both are among them, and each was witnessed 3/3 (`*.witness-ddmin.json`, `*.witness-ranked.json`).
- **Three ties are state changed inside the code under test,** as before: `terrascan.main` fills its dict,
  `meterbus.debug` sets its flag, and authnzerver caches its engine. The polluters call those functions; the reading
  does not follow calls into the package.

### Fourth batch (2026-12-08)

Positions 30–39 of the screening, run with the same revised ranking and procedure. Nothing changed in the ranking
between the third and fourth batches.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--|:--:|:--:|:--|:--|
| `metcli-met-request` | a module function replaced by a mock | 4 replays | **3 replays** | the polluter assigns `metcli.met_request` (score 1); that hypothesis held | `test_get_national` |
| `logx-plain-output` | a logging handler's formatter | 6 replays | 6 replays | no visible write: the formatter changes inside `log.set_default_format` | `test_formatted_output` |
| `crom-auto-id` | a string attribute on a module-level factory | 7 replays | **6 replays** | six tests assign `model.factory` attributes (score 1); that hypothesis held | `test_bad_autoid` |
| `sqs-polling-session` | a module global caching a client | 5 replays | 5 replays | no visible write: the global is set inside the module's own `_get_session` | `test_execute_with_whole` |

Both wins came from assignments the polluter's own source makes. sqs-polling's search named a different recorded
polluter from the one the incident was drafted with; each of the three recorded polluters reaches `_get_session`
and caches its mock. Every polluter found was witnessed 3/3.

### Fifth batch (2026-12-09)

Positions 40–49, with the same ranking and procedure.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--|:--:|:--:|:--|:--|
| `anonapi-factory-sequence` | a factory_boy sequence counter | 8 replays | 8 replays | no visible write: the counter advances inside factory calls | `test_job_parameter_set_validate` |
| `webssh-maxconn` | tornado's global options and a worker registry | 8 replays | **5 replays** | two tests assign shared state (score 1), the polluter through `clients[...]`; that hypothesis held | `test_app_with_too_many_connections` |
| `fissa-lowmemory` | a module global rebound to another module | 8 replays | 8 replays | no visible write: the rebinding happens inside `Experiment.__init__` | `test_lowmemorymode` |
| `tokendito-settings` | string settings in a module | 7 replays | 7 replays | no visible write: `process_arguments` sets them with `setattr` inside the package | `test_process_arguments` |

Every polluter found is a recorded one and was witnessed 3/3.

### Sixth batch (2026-12-09)

Positions 50–59, with the same ranking and procedure.

| Incident | Kind of state | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--|:--:|:--:|:--|:--|
| `clashogram-lang` | the `LANG` environment variable | 8 replays | **5 replays** | a test writing `LANGUAGE`, which the victim names, scored highest (4) and failed; the test writing `LANG` (3) held | `test_format_time_fa` |
| `myr-base-shared-task` | Celery's task registry | 4 replays | 4 replays | no visible write: the task registers inside Celery | `test_custom_task_routing` |
| `limitediterables-sleep` | the standard library's `time.sleep` | 2 replays | 2 replays | the polluter assigns `iterables.time.sleep` (score 1), but the order holds only the pair, so nothing is left to narrow | `test_no_limit` |
| `multiindex-session-fixture` | session-scoped fixtures | 5 replays | 5 replays | no visible write: the fixture objects change inside the container's methods | `test_modify` |
| `knack-parser-error` | a method replaced on a class | 8 replays | **3 replays** | the polluter assigns `CLICommandParser.error` (score 1); that hypothesis held | `test_nargs_parameter` |

Every polluter found is a recorded one and was witnessed 3/3. clashogram shows the ranking recover from a wrong
first hypothesis and still save replays.

### Seventh batch (2026-12-16)

Positions 60–69, with the same ranking and procedure. These five are also the held-out incidents of job policy 4
([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md), stage 4). Their kind of state is left out here:
nobody read their sources for it before that run. Its results describe the two mechanisms it found
([`../job-loop-policy4-heldout/`](../job-loop-policy4-heldout/README.md)).

| Incident | Plain narrowing | Ranked | Ranking | Polluter found |
|:--|:--:|:--:|:--|:--|
| `engfmt-constants` | 3 replays | 3 replays | no visible write: plain narrowing | `test_text_processing` |
| `sporco-plot` | 8 replays | 8 replays | no visible write: plain narrowing | `test_15` |
| `PyJsonFriendly-test-01` | 6 replays | 6 replays | no visible write: plain narrowing | `test_04` |
| `l293d-force-selection` | 5 replays | 5 replays | no visible write: plain narrowing | `test_pins_string_list` |
| `policyuniverse-expand` | 7 replays | 7 replays | no visible write: plain narrowing | `test_expand_minimize_over_policies_1` |

- **Five ties.** The reading found no shared-state write in any test before any of the five victims, so ranked search
  had no hypotheses and was plain narrowing. Every polluter found is a recorded one and was witnessed 3/3.
- **sporco's first searches timed out, and were rerun once.** On the first sporco container in a day, the opening
  replay of the 14-test captured order passed the 15 s limit in both strategies (15.5 s and 15.3 s), so neither
  search started. Rerun straight after, the same replay took 12.8 s and 13.3 s, and both searches finished. The
  timed-out attempts are kept in [`timed-out/`](timed-out/).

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

- **Wins come from visible writes.** Where the polluter writes state its own source names, ranking cut the replays
  (3 against 6, 6 against 7, 5 against 7). Where the state changes inside library calls (cornice's registry,
  scikit-hep's datasets, ljson's shared dict, easypy's modules, chuda's loggers, django-hug's settings, and in the
  third batch terrascan's findings, pyMeterBus's flag and authnzerver's engine), the static reading sees nothing, and
  ranking costs nothing: without hypotheses it is plain narrowing. A suspect that does write shared state, but not
  the victim's, costs a replay (coinbase).
- **Thirty-three held-out cases are not an evaluation.** Over the thirty-three, ranked search won eight times,
  tied twenty-four times and lost once, by a single replay. That cannot support a superiority claim, and the savings are small when
  the captured orders are only 14 tests long. Plain narrowing stays the default. The ties show what the ranking still
  misses: state that changes through calls into the code under test. The loss shows the cost of a real but
  irrelevant write.
- **Wall times are not comparable here.** The cornice runs overlapped with CI load on the same machine. Replay
  counts are the measure.
