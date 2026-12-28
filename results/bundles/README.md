# Evidence bundles for the signed verdicts

[ACTUAL RESULT, 2026-12-05 to 2026-12-28] Each signed verdict in [`../signed/`](../signed/) was packaged with
`ow export` and then replayed offline with `ow replay` against its repository's exported source tree, in the
verifier's image and with the verifier's seed. See [ADR 0006](../../docs/decisions/0006-evidence-bundles.md).

| Bundle | Signed verdict | Replay | alone · pair · restore · sham · transfer (replayed) |
|:--|:--|:--|:--|
| [`parse_it-claim-TEST_ENV`](parse_it-claim-TEST_ENV/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`parse_it-control-test_env`](parse_it-control-test_env/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`identixone-python-claim-IDENTIXONE_VERSION`](identixone-python-claim-IDENTIXONE_VERSION/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`identixone-python-control-VERSION`](identixone-python-control-VERSION/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`config-better-claim-XDG_CACHE_HOME`](config-better-claim-XDG_CACHE_HOME/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`config-better-control-XDG_CONFIG_HOME`](config-better-control-XDG_CONFIG_HOME/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`django-hug-claim-djhug.settings-Settings._Settings__shared_state`](django-hug-claim-djhug.settings-Settings._Settings__shared_state/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`django-hug-control-djhug.settings-Settings.camelcased_response_data`](django-hug-control-djhug.settings-Settings.camelcased_response_data/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`terrascan-claim-terrascan.terrascan-jsonOutput`](terrascan-claim-terrascan.terrascan-jsonOutput/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`terrascan-control-terrascan.terrascan-Rules.rules`](terrascan-control-terrascan.terrascan-Rules.rules/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`pyMeterBus-claim-meterbus.globals-g.debug`](pyMeterBus-claim-meterbus.globals-g.debug/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`pyMeterBus-control-meterbus.globals-g._field_defaults`](pyMeterBus-control-meterbus.globals-g._field_defaults/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`crom-claim-cromulent.model-factory.auto_id_type`](crom-claim-cromulent.model-factory.auto_id_type/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`crom-control-cromulent.model-factory.auto_assign_id`](crom-control-cromulent.model-factory.auto_assign_id/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`clashogram-claim-LANG`](clashogram-claim-LANG/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`clashogram-control-LANGUAGE`](clashogram-control-LANGUAGE/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |
| [`ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count`](ColonyScanalyser-claim-colonyscanalyser.base-Unique.id_count/report.md) | mechanism supported | **reproduced** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 |
| [`ColonyScanalyser-control-colonyscanalyser.base-Unique._id`](ColonyScanalyser-control-colonyscanalyser.base-Unique._id/report.md) | order witness only | **reproduced** | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 |

Each bundle's `report.md` is the reviewer's report. `<bundle>.replay.json` is the full, unsigned replay report,
with every trial. Each bundled `verdict.json` is byte-identical to the one in `results/signed/`, and the test suite
loads every bundle with the published key pinned.

No owner review is recorded: deciding whether to accept a finding is the maintainer's call, made with `ow review`.

## Replay one yourself

You need the project's source tree exported as its recipe describes (a git checkout with `.git` has a different
digest), and the guest image built from the recipe:

```bash
uv run ow replay results/bundles/parse_it-claim-TEST_ENV/manifest.json \
  --project workspaces/parse_it --public-key results/signed/verifier.pub \
  --container orderwitness-guest:parse_it-886d7de
```

On a machine that rebuilt the image, the report says that the replay ran in a different image than the verifier
used, and still compares the verdicts.

## Limits

- **Weakest form of reproduction.** These replays ran on the machine that produced the verdicts, in the same images,
  with the same seeds. All eighteen have since reproduced on a fresh GitHub-hosted runner
  ([`../reproduction/`](../reproduction/)).
- **Unsigned.** Replays are the maintainer's own check, not new evidence.
