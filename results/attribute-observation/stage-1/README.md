# ADR 0020, stage 1: observing attribute changes on the development pairs

[ACTUAL RESULT, 2026-12-15, development cases] The recorder's attribute observation
([ADR 0020](../../../docs/decisions/0020-observed-attribute-handles.md)) was run on the witnessed pair of each of the 32
incidents the job loop has seen: the 13 development incidents of [`results/job-loop-policy3/`](../../job-loop-policy3/)
and the 19 of [`results/job-loop-heldout/`](../../job-loop-heldout/). Each pair is the polluter and victim that the
incident's fixed-policy job submitted. It ran in the image that job used, with the recipe's runner settings: three
times plainly and three times observed, in interleaved blocks (plain first in blocks 0 and 2, observed first in
block 1). That makes 192 replays, run with [`measure.py`](measure.py) from a clean worktree at `10f6d83`, between
07:09 and 07:14 UTC. Every incident is graded HIGH for contamination, because its pair is public in iPFlakies.

**The stop rule's two checks both pass:**
1. **Observing changed no outcome.** All 32 pairs failed with their target failure 3/3 plainly and 3/3 observed.
2. **Observing fits the replay limit, by a wide margin.** The slowest snapshot plus comparison took 0.127 s, against
   the fast profile's 15 s per replay. No replay timed out. The slowest whole replay took 5.2 s (fissa, plain arm).

The recorder's estimate of what it keeps between snapshot and comparison (the names and digests, by
`sys.getsizeof`) was at most 117 KB, on crom's 566 recorded attributes, with a median of 2.3 KB. That is what the
recorder holds, not the guest's peak memory, which was not measured. The median wall time over all replays was 733 ms
plainly and 730 ms observed. The two arms ran on the same images in alternating order, but that difference is
well within the spread between replays, so it is not a measured overhead.

## The four signed attribute mechanisms are named

The four attribute handles that the verifier has signed `mechanism_supported` ([`results/signed/`](../../signed/))
each come back under exactly the name that was signed:

| Incident | Signed handle | Named by the observation |
|:--|:--|:--:|
| `crom-auto-id` | `attr:cromulent.model:factory.auto_id_type` | yes, alone |
| `django-hug-camelcase` | `attr:djhug.settings:Settings._Settings__shared_state` | yes, alone |
| `pyMeterBus-debug` | `attr:meterbus.globals:g.debug` | yes, alone |
| `terrascan-failures` | `attr:terrascan.terrascan:jsonOutput` | yes, with `Rules.rules` |

Three of these four polluters change the state inside a library call, which the static reading does not follow
([#71](https://github.com/professor3333/OrderWitness/issues/71)). This stage shows only that the names reach the
broker. Stage 3 tests whether a job restoring them reaches a verified mechanism.

## Every incident

"Named" counts the attribute names the event reported. "Recorded" counts attributes in the snapshot. "Skipped"
counts attributes whose values are not plain data. "Withheld" counts names dropped as credential-like.
"Unreachable" counts attributes whose module or owner was gone by the boundary. "Late modules" counts project modules
imported after the snapshot. The counts come from the first observed replay; the names were the same in all three.

| Incident | Plain | Observed | Named | Recorded | Skipped | Withheld | Unreachable | Late modules | Observing, s (median) | Wall ms, plain / observed (median) |
|:--|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| `anonapi-factory-sequence` | target_fail 3/3 | target_fail 3/3 | 0 | 64 | 54 | 0 | 0 | 0 | 0.028 | 838 / 908 |
| `authnzerver-create-user` | target_fail 3/3 | target_fail 3/3 | 0 | 25 | 39 | 0 | 0 | 0 | 0.034 | 2393 / 2302 |
| `chuda-verbose` | target_fail 3/3 | target_fail 3/3 | 2 | 45 | 21 | 0 | 0 | 1 | 0.021 | 432 / 434 |
| `clashogram-lang` | target_fail 3/3 | target_fail 3/3 | 0 | 1 | 0 | 0 | 0 | 0 | 0.023 | 656 / 674 |
| `coinbase-commerce-python-resource-map` | target_fail 3/3 | target_fail 3/3 | 0 | 16 | 8 | 0 | 0 | 0 | 0.032 | 546 / 702 |
| `config-better-xdg-cache` | target_fail 3/3 | target_fail 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0.023 | 475 / 472 |
| `cornice.ext.swagger-spec` | target_fail 3/3 | target_fail 3/3 | 1 | 33 | 5 | 0 | 0 | 0 | 0.041 | 1385 / 1454 |
| `crom-auto-id` | target_fail 3/3 | target_fail 3/3 | 1 | 566 | 427 | 0 | 0 | 0 | 0.040 | 675 / 574 |
| `django-hug-camelcase` | target_fail 3/3 | target_fail 3/3 | 1 | 41 | 12 | 0 | 0 | 0 | 0.041 | 930 / 1138 |
| `easypy-multiexception` | target_fail 3/3 | target_fail 3/3 | 0 | 176 | 88 | 0 | 175 | 0 | 0.026 | 659 / 631 |
| `epsagon-python-disable` | target_fail 3/3 | target_fail 3/3 | 5 | 200 | 75 | 3 | 0 | 0 | 0.077 | 1468 / 1463 |
| `fissa-lowmemory` | target_fail 3/3 | target_fail 3/3 | 0 | 10 | 5 | 0 | 0 | 1 | 0.123 | 3357 / 3150 |
| `identixone-environ` | target_fail 3/3 | target_fail 3/3 | 0 | 2 | 0 | 0 | 0 | 0 | 0.017 | 426 / 454 |
| `identixone-token` | target_fail 3/3 | target_fail 3/3 | 0 | 3 | 2 | 0 | 0 | 0 | 0.022 | 568 / 497 |
| `identixone-version` | target_fail 3/3 | target_fail 3/3 | 0 | 3 | 2 | 0 | 0 | 0 | 0.020 | 427 / 536 |
| `knack-parser-error` | target_fail 3/3 | target_fail 3/3 | 0 | 62 | 20 | 0 | 0 | 0 | 0.017 | 405 / 398 |
| `limitediterables-sleep` | target_fail 3/3 | target_fail 3/3 | 0 | 1 | 3 | 0 | 0 | 0 | 0.017 | 402 / 428 |
| `ljson-delete` | target_fail 3/3 | target_fail 3/3 | 6 | 22 | 35 | 0 | 0 | 0 | 0.025 | 681 / 785 |
| `logx-plain-output` | target_fail 3/3 | target_fail 3/3 | 0 | 3 | 0 | 0 | 0 | 0 | 0.014 | 398 / 403 |
| `metcli-met-request` | target_fail 3/3 | target_fail 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0.025 | 571 / 694 |
| `multiindex-session-fixture` | target_fail 3/3 | target_fail 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0.018 | 405 / 390 |
| `myr-base-shared-task` | target_fail 3/3 | target_fail 3/3 | 0 | 2 | 0 | 0 | 0 | 0 | 0.021 | 852 / 761 |
| `parse_it-envvar` | target_fail 3/3 | target_fail 3/3 | 0 | 2 | 0 | 0 | 0 | 0 | 0.026 | 662 / 631 |
| `pyMeterBus-debug` | target_fail 3/3 | target_fail 3/3 | 1 | 321 | 158 | 0 | 0 | 0 | 0.053 | 766 / 860 |
| `pydbvolve-load-config` | target_fail 3/3 | target_fail 3/3 | 0 | 12 | 1 | 0 | 0 | 0 | 0.035 | 729 / 912 |
| `scikit-hep-numpydataset` | target_fail 3/3 | target_fail 3/3 | 0 | 14 | 15 | 0 | 0 | 0 | 0.040 | 1575 / 1391 |
| `sqs-polling-session` | target_fail 3/3 | target_fail 3/3 | 0 | 1 | 0 | 1 | 0 | 0 | 0.027 | 1131 / 1012 |
| `terrascan-failures` | target_fail 3/3 | target_fail 3/3 | 2 | 18 | 1 | 0 | 0 | 0 | 0.032 | 1616 / 1606 |
| `tokendito-settings` | target_fail 3/3 | target_fail 3/3 | 0 | 0 | 8 | 0 | 0 | 4 | 0.044 | 1011 / 961 |
| `vcdriver-config` | target_fail 3/3 | target_fail 3/3 | 1 | 5 | 7 | 0 | 0 | 0 | 0.066 | 1859 / 1458 |
| `wcraas_common-env` | target_fail 3/3 | target_fail 3/3 | 0 | 0 | 6 | 0 | 0 | 0 | 0.021 | 477 / 535 |
| `webssh-maxconn` | target_fail 3/3 | target_fail 3/3 | 6 | 50 | 13 | 0 | 0 | 0 | 0.040 | 1382 / 1106 |

The names reported, by incident:

- `chuda-verbose`: `chuda.app:App.config`, `chuda.utils:DEFAULT_LOGGER_CONFIG`
- `cornice.ext.swagger-spec`: `cornice_swagger.swagger:CorniceSwagger.swagger`
- `crom-auto-id`: `cromulent.model:factory.auto_id_type`
- `django-hug-camelcase`: `djhug.settings:Settings._Settings__shared_state`
- `epsagon-python-disable`: five attributes of `epsagon.trace:trace_factory` (`app_name`, `collector_url`,
  `logging_tracing_enabled`, `metadata_only`, `url_patterns_to_ignore`)
- `ljson-delete`: `data` and `header_descriptor`, in each of `test.data`, `test.test_ljson_disk` and
  `test.test_ljson_mem`
- `pyMeterBus-debug`: `meterbus.globals:g.debug`
- `terrascan-failures`: `terrascan.terrascan:Rules.rules`, `terrascan.terrascan:jsonOutput`
- `vcdriver-config`: `vcdriver.config:_config`
- `webssh-maxconn`: `tests.test_app:OtherTestBase.body`, `.encodings`, `.sshserver_port`, `tests.test_app:clients`,
  `webssh.handler:clients`, `webssh.worker:clients`

So 10 of the 32 pairs name at least one attribute. On those, a policy 4 job spends one more replay on each named
attribute it restores, until one rescues the victim or the budget runs out. Every witnessed pair also costs the one
observing replay.

## A first run, and the fix it led to

The first run, at `8e95e69`, is kept as [`runs-before-fix.jsonl`](runs-before-fix.jsonl). It passed both checks
(no outcome changed, no timeout, slowest observing 0.182 s), but it showed a flaw on easypy. easypy's polluter has a
fixture that removes every `easypy` module from `sys.modules`. Each attribute recorded in those modules then read as
changed, and the report was cut at its 64-name cap. A restore in place cannot reach an attribute of a module that is
no longer loaded, so `10f6d83` counts such attributes as unreachable instead of naming them (175 for easypy). The
table above comes from the run at the fix. The verdicts of the two runs are the same; only easypy's report differs.

## Files and how to rerun

- [`runs.jsonl`](runs.jsonl): one line per replay, at `10f6d83`. Each line has the incident, the arm, the block,
  the classified outcome, the wall time, the image ID and the observation event's fields. Names and counts only:
  the recorder never reports a value or a digest.
- [`runs-before-fix.jsonl`](runs-before-fix.jsonl): the first run, at `8e95e69`.
- [`measure.py`](measure.py) and [`summarize.py`](summarize.py): the measurement, and the table and checks above.

```sh
git worktree add ../ow-10f6d83 10f6d83 && cd ../ow-10f6d83 && uv sync --frozen
uv run python <repo>/results/attribute-observation/stage-1/measure.py <repo> runs.jsonl
python3 <repo>/results/attribute-observation/stage-1/summarize.py runs.jsonl
```

`measure.py` needs each recipe's source in `workspaces/`. It looks images up by the ID that the published job
recorded, so it runs unchanged only on the machine that ran those jobs. Elsewhere, build the images from
[`recipes/`](../../../recipes/), and their IDs will differ.
