# ADR 0011: Module-attribute state handles with JSON values, restored in place

- **Status:** Accepted (by the owner, 2026-12-07); stages 1 to 3 done; held-out check 2026-12-08
- **Date:** 2026-12-07
- **Amended by:** [ADR 0020](0020-observed-attribute-handles.md): jobs observe attribute handles
  instead of a curator declaring them

## Context

The mechanism check tests one kind of state handle, an environment variable (`env:NAME`). The blueprint's next
adapter is narrower than what the screening found: it may set "only a predeclared plain module attribute of an exact
builtin type", a scalar.

Of the eight incidents confirmed by the pre-registered screening, two are environment variables (`wcraas_common`,
`config-better`; the second is a signed mechanism). The other six share state that a scalar adapter cannot reach.
Read from their source:

| Incident | Where the state lives | How the victim reaches it |
|:--|:--|:--|
| `vcdriver` | `vcdriver.config._config`, a dict of dicts of strings | `read()` returns a deep copy of the module global at call time |
| `ljson` | `test.data.header_descriptor`, a nested dict | the test modules bound the same object with `from .data import header_descriptor`; the polluter's shallow copy changes a nested dict in place |
| `django-hug` | `djhug.settings.Settings._Settings__shared_state`, a class-level dict | every `Settings()` instance uses that dict as its `__dict__` |
| `chuda` | the logging registry's `default` logger | through `logging.getLogger` |
| `easypy` | `sys.modules` | through imports |
| `cornice.ext.swagger` | state inside the library | through the library's own calls |

Three of the six hold their state in a module or class attribute whose value is plain data: dicts, lists, strings,
numbers. None of the three is a scalar. Two of the three share the object under several names, so putting a value
back by rebinding the attribute would leave the victim holding the polluted object.

## Decision

**A second handle kind, `attr:MODULE:QUALNAME`,** for example `attr:vcdriver.config:_config` or
`attr:djhug.settings:Settings._Settings__shared_state`. `QUALNAME` is a dotted path of identifiers from the module to
the attribute. Handles are declared by the curator in the incident or candidate; a model never names one (invariant
6). Names that look like credentials are refused, as for environment keys.

**Values are JSON data, checked by exact type.** A value qualifies only if it is `None`, `bool`, `int`, `float`,
`str`, a `list` of qualifying values, or a `dict` with `str` keys and qualifying values, exact types only (no
subclasses), nested at most 32 levels, at most 64 KiB serialized. Exact types make the JSON round trip lossless: no
tuple becomes a list, no integer key becomes a string. A value that does not qualify makes the arm invalid, with the
reason; it is never coerced. Nothing is pickled or evaluated.

**Snapshot after collection, never by importing.** The environment snapshot is taken when the session starts. An
attribute snapshot waits until collection has finished and before the first test runs, so modules are imported in
pytest's own order. If the module is not already in `sys.modules` by then, the handle is unavailable and the arm is
invalid: the recorder never imports a module itself, because an early import can change the very behaviour under
test.

**Restore and transfer in place.**
- A `dict` is restored with `clear()` and `update()` from a fresh deep copy of the snapshot, and a `list` with slice
  assignment. The object keeps its identity, so every name bound to it, and every instance using it as `__dict__`,
  sees the restored value.
- A scalar attribute is rebound with `setattr`.
- If the attribute's current value has a different type from the value to apply (for example, the polluter rebound
  a dict to a string), the attribute is rebound. The intervention event keeps its existing shape, so it does not
  say whether identity was preserved.

Restore applies the snapshot; transfer applies a donor's value captured after the polluter's teardown, through the
same verifier-owned channel environment values use. As today, only whether the state changed is reported; values
never leave the guest except through that channel (invariant 7).

**The sham gets an attribute placebo:** a predeclared dict attribute of the recorder module itself that no project
touches, restored with the same in-place code path, so the sham exercises the same instrumentation as the restore.

**Pilot qualification before use** (blueprint §19): for each incident, the untouched pair and the pair with a no-op
attribute instrumentation must agree, three trials each, before an `attr:` verdict counts.

## Staged implementation

The owner accepted this on the condition that it is built in stages, each stopping the work if it fails:

1. **Handles and the recorder, on fixtures** (done). `attr:` handles parse and are refused when malformed,
   credential-like or aimed at the recorder. The recorder snapshots after collection, resolves statically, restores
   dicts and lists in place, rebinds scalars, and emits no event for anything it cannot read as plain data, so those
   arms are invalid. On a fixture whose victim reads a module dict through `from shared import SETTINGS`, the handle
   is a supported mechanism, a second attribute the polluter also changes is order witness only, and an unreadable
   attribute or an unimported module gives invalid arms. The same tests pass under Python 3.8 with pytest 4.6 and
   6.2, and inside the container runner.
2. **Five-arm checks on `vcdriver`, `ljson` and `django-hug`**, controller-side, after a no-op instrumentation
   check shows the attribute machinery does not change each pair's outcome (done,
   [`results/attribute-handles/`](../../results/attribute-handles/)). Every no-op check left the outcome unchanged.
   django-hug's shared-state dict is a **supported mechanism**, and its near-miss control is order witness only.
   ljson is an interaction of two attributes, neither of which explains the failure alone, and vcdriver's config is
   sufficient but not the whole cause, because environment variables stay set. Both are order witness only.
3. **Signed verdicts and bundles** for what passes (done): django-hug's claim and control are signed and bundled
   ([`results/signed/`](../../results/signed/)), and both bundles reproduced offline.

If none of the three is supported in stage 2, the code stays, the order witnesses are published, and adapters are
not extended further. The three incidents are development cases for this adapter; a claim that it generalises needs
incidents from the screening ledger's next positions.

**Held-out check (2026-12-08).** With the adapter unchanged, the handles for the next screening batch (positions
20–29) were declared before any arm ran. Two of its six incidents keep state an attribute handle can name, and both
are supported mechanisms: terrascan's findings dict and pyMeterBus's debug flag. A near-miss environment variable
that epsagon-python's polluter also sets is order witness only, and coinbase-commerce-python's registry of classes
fails closed with invalid arms ([`results/attribute-handles/`](../../results/attribute-handles/)). Both
positives were then signed by the verifier, each with a near-miss control that ended as order witness only
([`results/signed/`](../../results/signed/)). On the following batch (positions 30–39), crom's factory attribute
is the one incident in reach, and it is also a supported mechanism, with its declared near-miss order witness only;
both were then signed.

## Expected reach

If it works as proposed, it can test `vcdriver`, `ljson` and `django-hug`: three of the six non-environment
incidents. It cannot reach `chuda`, `easypy` or `cornice.ext.swagger`; they need different adapters or remain order
witnesses. Whether the three actually come out as supported mechanisms is unknown until the arms run: restoring a
dict in place can still fail if the victim also depends on state derived from it (for example, `vcdriver`'s
environment variables, which `load()` reads again).

## Consequences

- The verifier, candidate, bundle and report formats gain a handle kind. Existing `env:` verdicts and bundles stay
  byte-identical.
- The in-guest recorder grows: it must stay dependency-free and run on Python 3.6 and pytest 4.6 guests.
- Captured values can hold secrets even under a harmless name (`vcdriver`'s `_config` has password fields). They stay
  inside the guest and the verifier's channel, as environment values do; the credential-name check alone does not
  protect them, so the curator declares each handle deliberately.

## Alternatives considered

- **Scalars only, as the blueprint states.** Reaches none of the six incidents.
- **Pickle or `repr` to capture arbitrary objects.** Rejected: loading a pickle runs code, and `repr` round trips are
  not exact. Both would let the state under test decide what the instrumentation executes.
- **Rebind instead of restoring in place.** Rejected: it fails exactly the aliasing cases (`ljson`, `django-hug`).
- **Snapshot when the session starts, importing the module if needed.** Rejected: importing early changes import
  order, and instrumentation must not alter the failure.
- **Adapters for loggers or `sys.modules`.** Deferred: each needs its own semantics and evidence first.
