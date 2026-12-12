# Attribute handles on real repositories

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

## Held out: the third screening batch

[ACTUAL RESULT, 2026-12-08] After stage 3 the adapter was left unchanged and run on incidents it had never seen:
the six from positions 20–29 of the screening ([`../screening/`](../screening/)). Before any check ran, the handles,
the procedure and what each result would mean were written down ([`heldout/DECLARED.md`](heldout/DECLARED.md)).
The procedure is stage 2's: a no-op check of three trials per condition, then `ow verify` with seed 301, five arms of
three trials, on each recipe image, with the polluter the incident was drafted with.

Read from the source, two of the six hold state an attribute handle can name. Of the other four, epsagon-python's
polluter also sets an environment variable, which was declared as a near-miss, and coinbase-commerce-python's
registry holds classes, which was declared to show what happens outside the adapter. pydbvolve's replaced functions
and authnzerver's cached database engine were not checked: no adapter can name them.

| Incident | Handle, declared beforehand | No-op check | alone · pair · restore · sham · transfer | Verdict |
|:--|:--|:--|:--|:--|
| `terrascan-failures` | `attr:terrascan.terrascan:jsonOutput` | unchanged, 6/6 | pass · target · **pass** · target · **target** | **mechanism supported** |
| `pyMeterBus-debug` | `attr:meterbus.globals:g.debug` | unchanged, 6/6 | pass · target · **pass** · target · **target** | **mechanism supported** |
| `epsagon-python-disable` | `env:DISABLE_EPSAGON_PATCH` (near-miss) | unchanged, 6/6 | pass · target · target · target · pass | order witness only, as declared |
| `coinbase-commerce-python-resource-map` | `attr:coinbase_commerce.util:RESOURCE_MAP` (outside the adapter) | no event in 6/6 | pass · target · invalid · target · invalid | order witness only, as declared |

Every cell is three of three trials.

- **terrascan.** `terrascan.terrascan.jsonOutput` is a module-level dict whose `failures` list `main` appends to
  and never clears. Restoring the snapshot in place rescues the victim. Transferring a donor's dict into a clean
  victim makes `main` exit with code 4 instead of 0, so the victim fails exactly as after the polluter.
- **pyMeterBus.** `meterbus.globals.g.debug` is a boolean on a class the whole package shares. It is rebound with
  `setattr`. A single boolean is the closest of all the cases to the blueprint's original scalar-only adapter.
- **epsagon-python, a handle the polluter changes but the victim does not need.** The polluter sets
  `DISABLE_EPSAGON_PATCH` while it reloads `epsagon`, but the victim fails because the reload rebound
  `python_wrapper` to a no-op. Restoring the variable leaves the failure, and transferring it reproduces nothing.
  The verifier declines the handle.
- **coinbase-commerce-python, failing closed.** `RESOURCE_MAP` maps names to classes, which are not JSON data. The
  recorder emitted no intervention event, so every restore and transfer trial is invalid (`intervention_missing`,
  `donor_invalid`), and no cause is claimed.

**Both incidents in the adapter's reach are supported mechanisms, and neither declared negative passed.** These are
controller-side runs. Both mechanisms were then signed by the independent verifier with seeds it chose, each with a
near-miss control declared beforehand that correctly ended as order witness only ([`../signed/`](../signed/)). Two
positives and two negatives are a check that the adapter carries over
to incidents it was not built on, not an estimate of how often it works. Four of the six held-out incidents keep
their state where neither adapter reaches.

### Fourth batch

[ACTUAL RESULT, 2026-12-08] The same procedure on positions 30–39, declared beforehand
([`heldout/DECLARED-batch-4.md`](heldout/DECLARED-batch-4.md)). One of the four incidents keeps state an attribute
handle can name; the others are a mock, a logging handler and a cached client, and were not checked.

| Incident | Handle, declared beforehand | No-op check | alone · pair · restore · sham · transfer | Verdict |
|:--|:--|:--|:--|:--|
| `crom-auto-id` | `attr:cromulent.model:factory.auto_id_type` | unchanged, 6/6 | pass · target · **pass** · target · **target** | **mechanism supported** |
| `crom-auto-id` | `attr:cromulent.model:factory.auto_assign_id` (near-miss) | as above | pass · target · target · target · pass | order witness only, as declared |

`cromulent.model.factory` is a module-level instance, and `auto_id_type` a string in its `__dict__`. The polluter
also assigns `auto_assign_id`, but to `True`, the value it already had, so every near-miss trial reports no change.
Across both held-out batches, all three incidents within the adapter's reach are supported mechanisms, and none of
the three declared negatives passed. crom's claim and its near-miss were then signed by the independent verifier
with the same outcomes ([`../signed/`](../signed/)).

### Fifth batch

[ACTUAL RESULT, 2026-12-09] No attribute check ran on positions 40–49, as declared beforehand
([`heldout/DECLARED-batch-5.md`](heldout/DECLARED-batch-5.md)). tokendito keeps plain strings in
`tokendito.settings`, but the credential-name policy refuses every handle in that module, even
`attr:tokendito.settings:aws_region`, because the module name contains `TOKEN`. The policy denies by substring, so
this is a refusal by design and a cost of being conservative, not a test of the adapter. The other three incidents
keep state no adapter can name: a factory_boy counter, tornado's options object and a module rebound to another
module.

### Sixth batch

[ACTUAL RESULT, 2026-12-09] Declared beforehand ([`heldout/DECLARED-batch-6.md`](heldout/DECLARED-batch-6.md)).
One incident keeps state a handle can name, and it is an environment variable, so the environment adapter, not the
attribute adapter, is what this checks.

| Incident | Handle, declared beforehand | No-op check | alone · pair · restore · sham · transfer | Verdict |
|:--|:--|:--|:--|:--|
| `clashogram-lang` | `env:LANG` | unchanged, 6/6 | pass · target · **pass** · target · **target** | **mechanism supported** |
| `clashogram-lang` | `env:LANGUAGE` (near-miss) | as above | pass · target · target · target · pass | order witness only, as declared |

The declaration's reason for the near-miss was partly wrong: it said the polluter never touches `LANGUAGE`, but the
test class's `setUp` sets `LANGUAGE` for every test, the polluter included, and every near-miss trial reports a
change. The expected verdict held anyway, because the victim sets `LANGUAGE` again itself, so restoring or
transferring it changes nothing. The other four incidents keep state no adapter can name. Both handles were then
signed by the independent verifier with the same outcomes, from a declaration written before anything was frozen
([`../signed/`](../signed/)).

## Files

- `<incident>.noop.json`: the instrumentation check, every trial with its intervention events.
- `<incident>.<handle>.verify.json`: the full five-arm report, every trial. Only whether a state changed is recorded,
  never a value.
- [`heldout/`](heldout/): the same files for the held-out checks, with `DECLARED.md` (third batch),
  `DECLARED-batch-4.md`, `DECLARED-batch-5.md` and `DECLARED-batch-6.md`, each written before its checks ran.
