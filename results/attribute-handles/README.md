# Attribute handles on real repositories: stage 2

[ACTUAL RESULT, 2026-12-07] Stage 2 of [ADR 0011](../../docs/decisions/0011-module-attribute-handles.md): five-arm
checks with module-attribute handles on the three screened incidents whose state is plain data in a module or class
attribute. These are controller-side runs (`ow verify`), not signed verdicts. Signed verdicts follow for what holds
([`../signed/`](../signed/)).

## Instrumentation does not change the outcome

Before any arm counted, each handle went through a no-op check, three trials each (`*.noop.json`): the victim alone
with a restore applied at the victim still passed, and the polluter and victim with a restore applied before the
polluter still failed with the target. Every trial carried one intervention event, and none changed anything.

| Incident | Handle | Victim alone, restore at victim | Pair, restore before polluter |
|:--|:--|:--:|:--:|
| `django-hug-camelcase` | `attr:djhug.settings:Settings._Settings__shared_state` | pass 3/3, unchanged | target 3/3, unchanged |
| `ljson-delete` | `attr:test.data:header_descriptor` | pass 3/3, unchanged | target 3/3, unchanged |
| `vcdriver-config` | `attr:vcdriver.config:_config` | pass 3/3, unchanged | target 3/3, unchanged |

## Five-arm results

| Incident | Handle | alone · pair · restore · sham · transfer | Verdict |
|:--|:--|:--|:--|
| `django-hug-camelcase` | `…:Settings._Settings__shared_state` | pass · target · **pass** · target · **target** | **mechanism supported** |
| `django-hug-camelcase` | `…:Settings.camelcased_response_data` (near-miss control) | pass · target · target · target · pass | order witness only |
| `ljson-delete` | `attr:test.data:header_descriptor` | pass · target · other failure · target · pass | order witness only |
| `ljson-delete` | `attr:test.data:data` | pass · target · pass · target · other failure | order witness only |
| `vcdriver-config` | `attr:vcdriver.config:_config` | pass · target · other failure · target · target | order witness only |

Every cell is three of three trials.

- **django-hug.** `djhug.settings.Settings` keeps its values in a class-level dict that every instance uses as its
  `__dict__`. Restoring that dict in place rescues the victim, and transferring a donor's dict into a clean victim
  reproduces the failure. The class attribute with the same name as the setting is a near-miss control: the polluter
  never changes it, so restoring or transferring it does nothing. This is the first mechanism on a real repository
  that is not an environment variable.
- **ljson is an interaction.** The polluter marks a column unique in `header_descriptor` and adds a row to `data`;
  the victim fails when it inserts that row again and the uniqueness check rejects it. Restoring the header gives a
  different failure; restoring `data` rescues the victim, but transferring `data` alone gives a different failure.
  Neither single handle explains the failure, so no cause is claimed.
- **vcdriver is partial.** Transferring the polluted `_config` alone reproduces the failure, but restoring it moves
  the failure elsewhere: the polluter also leaves `vcdriver_*` environment variables set. The single handle is
  sufficient but not the whole cause, the same pattern as `wcraas_common` (`../search-heldout/`).

**One supported mechanism out of three** meets ADR 0011's condition for continuing. The three incidents are development
cases for this adapter; a claim that it generalises needs incidents it has not seen.

## Files

- `<incident>.noop.json`: the instrumentation check, every trial with its intervention events.
- `<incident>.<handle>.verify.json`: the full five-arm report, every trial. Only whether a state changed is recorded,
  never a value.
