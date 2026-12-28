# Signed verdicts on real repositories

[ACTUAL RESULT, 2026-12-05 to 2026-12-28] Each claim was frozen by the controller (`ow freeze`), then replayed and
signed by the independent verifier (`ow-verifier verify`). The verifier re-checked the source tree, drew its own
schedule seed, and ran all five arms three times each in fresh containers built from the candidate's image. See
[ADR 0005](../../docs/decisions/0005-independent-signing-verifier.md).

| Repository | Handle | Role | Verdict | Arms (alone · pair · restore · sham · transfer) | Seed |
|:--|:--|:--|:--|:--|--:|
| parse_it @ `886d7de` | `env:TEST_ENV` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 356061167 |
| parse_it @ `886d7de` | `env:test_env` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1912046641 |
| identixone-python @ `232e5df` | `env:IDENTIXONE_VERSION` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 856075591 |
| identixone-python @ `232e5df` | `env:VERSION` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1560503790 |
| config-better @ `c14638d` | `env:XDG_CACHE_HOME` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 2094894073 |
| config-better @ `c14638d` | `env:XDG_CONFIG_HOME` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 785471611 |
| django-hug @ `778b16f` | `attr:djhug.settings:Settings._Settings__shared_state` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 395744240 |
| django-hug @ `778b16f` | `attr:djhug.settings:Settings.camelcased_response_data` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1170035621 |
| terrascan @ `fd4ca9d` | `attr:terrascan.terrascan:jsonOutput` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 638671896 |
| terrascan @ `fd4ca9d` | `attr:terrascan.terrascan:Rules.rules` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1255326286 |
| pyMeterBus @ `bc853aa` | `attr:meterbus.globals:g.debug` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 285624986 |
| pyMeterBus @ `bc853aa` | `attr:meterbus.globals:g._field_defaults` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 775044101 |
| crom @ `98bb6be` | `attr:cromulent.model:factory.auto_id_type` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 1977069801 |
| crom @ `98bb6be` | `attr:cromulent.model:factory.auto_assign_id` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1433834626 |
| clashogram @ `5b8cc18` | `env:LANG` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 938972176 |
| clashogram @ `5b8cc18` | `env:LANGUAGE` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 305069623 |
| ColonyScanalyser @ `38034b7` | `attr:colonyscanalyser.base:Unique.id_count` | claim | **mechanism supported** | 3/3 · 3/3 · 3/3 · 3/3 · 3/3 | 2093585889 |
| ColonyScanalyser @ `38034b7` | `attr:colonyscanalyser.base:Unique._id` | near-miss control | order witness only | 3/3 · 3/3 · 0/3 · 3/3 · 0/3 | 1047560363 |

Each arm shows how many trials gave the expected result: pass for alone and restore, the target failure for pair,
sham and transfer. For each control, the pair still reproduces, but restoring or transferring the wrong key changes
nothing, so the cause stays empty.

The config-better rows (2026-12-07) are the first signed mechanism on an incident from the
[pre-registered screening](../screening/), not one chosen by hand. Its polluter sets three `XDG_*` variables; the
victim reads only `XDG_CACHE_HOME`, so `XDG_CONFIG_HOME` is the near-miss control.

The django-hug rows (2026-12-07) are the first signed mechanism that is not an environment variable. The handle is a
module attribute ([ADR 0011](../../docs/decisions/0011-module-attribute-handles.md)): `djhug.settings.Settings` keeps
its values in a class-level dict that every instance uses as its `__dict__`, restored in place. The near-miss control
is the class attribute with the setting's own name, which the polluter never changes. File names write the handle's
`MODULE:QUALNAME` colon as `-`.

The terrascan and pyMeterBus rows (2026-12-08) are the first signed mechanisms on incidents the attribute adapter was
not developed on: the held-out check of the third screening batch
([`../attribute-handles/`](../attribute-handles/)). The claims and controls were written down before anything was
frozen ([`heldout-declared.md`](heldout-declared.md)).
- **terrascan's control is a real write the victim does not need.** The polluter appends rule names to the
  class-level list `Rules.rules`, and every control trial reports that the list had changed. But terrascan's exit
  code depends only on `jsonOutput`, so restoring the list leaves the failure and transferring it reproduces nothing.
- **pyMeterBus's control sits on the same class as the cause.** `g._field_defaults` is an empty dict on the
  namedtuple class that holds `debug`, and nothing touches it.
- pyMeterBus's image is built for linux/amd64, so on the development machine its trials ran under emulation.

The crom rows (2026-12-08) come from the next held-out batch, declared the same way
([`heldout-declared-batch-4.md`](heldout-declared-batch-4.md)). The cause is a string on the module-level factory
instance, `cromulent.model.factory.auto_id_type`, which the polluter sets to `"broken"`. The control is the
factory's `auto_assign_id`, which the polluter also assigns, but to the value it already had, so no control trial
saw it change.

The clashogram rows (2026-12-12) come from the sixth batch's held-out check, declared the same way
([`heldout-declared-batch-6.md`](heldout-declared-batch-6.md)), and are the first held-out mechanism that is an
environment variable. The polluter sets `LANG` to `fa` and never restores it; the victim formats a time in whatever
locale `LANG` names. The control is `LANGUAGE`, which the test class's `setUp` changes for every test, the polluter
included, so every control trial saw it change. It still explains nothing: the victim sets `LANGUAGE` again itself
before reading it, so restoring it leaves the failure and transferring it reproduces nothing.

The ColonyScanalyser rows (2026-12-28) are the first signed pair on a project whose package lives only under `src/`
([ADR 0050](../../docs/decisions/0050-source-roots.md)), declared in
[`declared-colonyscanalyser.md`](declared-colonyscanalyser.md). `Unique` numbers its instances from a counter on the
class, `id_count`, and the victim expects to get number 1. The polluter creates an object of a subclass, which takes
that number. The control is `Unique._id`, the attribute the victim's assertion reads through the `id` property. Each instance
holds its own and the class never has one, so no control trial saw it change. The claim was expected to hold: the same
handle had already been signed on the screening image ([`source-roots`](../source-roots/README.md)).

## Files

- `verifier.pub` is the verifier's Ed25519 public key, ID `4f921ebf728ca770…`. Its private key never leaves the
  verifier's own key directory.
- `<repository>-<role>-<handle>.candidate.json` is the frozen claim: the incident, polluter and handle, pinned to the
  project's tree digest and the guest image's ID.
- `<repository>-<role>-<handle>.verdict.json` is the signed verdict: the candidate, the tree digests before and
  after, all fifteen trials, and the verifier's key ID, software and uid.

No third-party source, captured value or account name appears in these files. Images are identified by local
content-addressed IDs, built on arm64 from the recipes in [`recipes/`](../../recipes/).

## Check them

```bash
for c in results/signed/*.candidate.json; do
  uv run ow check --public-key results/signed/verifier.pub \
    --candidate "$c" --verdict "${c%.candidate.json}.verdict.json"
done
```

The test suite runs the same check on every commit, so a verdict that stops verifying fails CI.

## Limits

- Both programs ran as the same operating-system user (uid 501) on the development machine. Only the key's file
  permissions and the enforced import boundary separated them. `ow check` reports this.
- **One re-run.** An earlier signed run of the parse_it `TEST_ENV` claim (seed 969337459) also gave mechanism
  supported. Its file was overwritten by the `test_env` control, because macOS file names are case-insensitive. That
  is why files are now named by role. The claim was verified again, and the table shows the re-run.
- Re-verifying elsewhere needs the same images, rebuilt from the recipes. A rebuilt image may have a different ID,
  which means a new candidate.
