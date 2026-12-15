# Job policy 4 on the development incidents

[ACTUAL RESULT, 2026-12-15, development incidents] `ow investigate` with job policy 4
([ADR 0020](../../docs/decisions/0020-observed-attribute-handles.md), stage 3), the fixed policy alone with no model, on
the 32 incidents the job loop has seen. The incidents, what is reported and the expected outcomes were committed in
[`DECLARED.md`](DECLARED.md) at `930fc92`, and pushed at 09:29:48 UTC, before the first job started at 09:29:53. The
jobs ran at that commit, on each recipe's image and source tree, under the default budget. Every incident is graded
HIGH for contamination, since its pair is public in iPFlakies ([benchmark index](../../benchmark/public/README.md)).

**The stop rule passes.** All four attribute mechanisms that had been signed by hand were reached by the job on its
own, and the independent verifier supported each claim: crom, django-hug, pyMeterBus and terrascan.

**Against the declaration:**
1. **Polluters: held.** Each job found policy 3's polluter, on 32 of 32. The references held on the first try on 31.
   metcli's first `alone` replay hit the 15 s limit, 4 s after the host woke from sleep. The policy replayed it, it
   passed, and the job went on. That cost one replay more than declared.
2. **The 22 incidents that named no attribute: held.** Each made policy 3's claim, at one replay more, or two for
   metcli. That is the four environment-key mechanisms, plus 18 order witnesses.
3. **The four signed attribute mechanisms: held.** Each was claimed on its signed handle, at the declared replay
   count. terrascan restored `Rules.rules` first, which did not rescue the victim, then `jsonOutput`, which did. The
   verifier supported all four.
4. **ljson: the claim and the verdict held; the declared reason did not.**
   - The job claimed `attr:test.test_ljson_disk:data` in 10 replays, and the verifier returned `order_witness_only`,
     as declared. It is the first job claim the verifier has refused.
   - The declaration expected a transfer that fails differently. Instead, all three transfer trials were *invalid*
     (`donor_invalid`).
   - The donor replays the polluter alone. The polluter's test module never imports `test.test_ljson_disk`, so the
     donor had no value to capture. A trial that cannot run counts as invalid, and the verifier withholds the
     mechanism.
   - The other arms came out as the claim needs: restore 3/3 pass, sham 3/3 target failure. So restoring the binding
     rescues the victim, but transfer was never tested.
5. **vcdriver: held.** It stays an order witness, in 9 replays (7). The environment key's restore left the target
   failure. The restore of `attr:vcdriver.config:_config` failed differently.
6. **The four incidents with no expectation:**
   - **chuda**: two names. Restoring `chuda.app:App.config` left the target failure. Restoring
     `chuda.utils:DEFAULT_LOGGER_CONFIG` rescued the victim, and the verifier supported the claim. This is a new
     mechanism, and ADR 0020 had expected chuda to stay an order witness.
   - **cornice.ext.swagger**: one name; its restore left the target failure.
   - **epsagon**: five names; each restore left the target failure.
   - **webssh**: six names; each restore left the target failure.

   The last three stay order witnesses.

**Replays: 247, one more than the declared 236–246.** The declared count assumed every reference held on the first
try. The 247 break down as:
- 193 from policy 3;
- 32 observing replays;
- 7 restores declared for the attribute incidents;
- 14 restores for the four undeclared incidents, the top of the declared range;
- 1 for metcli's replayed reference.

| Incident | Names observed | Claim | Verifier | Replays (policy 3) | Time |
|:--|:--:|:--|:--|:--:|--:|
| `anonapi-factory-sequence` | 0 | order witness (`inseparable`) |  | 9 (8) | 22 s |
| `authnzerver-create-user` | 0 | order witness (`inseparable`) |  | 9 (8) | 41 s |
| `chuda-verbose` | 2 | mechanism `attr:chuda.utils:DEFAULT_LOGGER_CONFIG` | supported | 10 (7) | 18 s |
| `clashogram-lang` | 0 | mechanism `env:LANG` | supported | 7 (6) | 14 s |
| `coinbase-commerce-python-resource-map` | 0 | order witness (`inseparable`) |  | 10 (9) | 17 s |
| `config-better-xdg-cache` | 0 | mechanism `env:XDG_CACHE_HOME` | supported | 11 (10) | 21 s |
| `cornice.ext.swagger-spec` | 1 | order witness (`inseparable`) |  | 10 (8) | 25 s |
| `crom-auto-id` | 1 | mechanism `attr:cromulent.model:factory.auto_id_type` | supported | 8 (6) | 14 s (rerun) |
| `django-hug-camelcase` | 1 | mechanism `attr:djhug.settings:Settings._Settings__shared_state` | supported | 9 (7) | 25 s |
| `easypy-multiexception` | 0 | order witness (`inseparable`) |  | 9 (8) | 20 s |
| `epsagon-python-disable` | 5 | order witness (`inseparable`) |  | 14 (8) | 55 s (rerun) |
| `fissa-lowmemory` | 0 | order witness (`inseparable`) |  | 9 (8) | 55 s (rerun) |
| `identixone-environ` | 0 | order witness (`inseparable`) |  | 4 (3) | 4 s |
| `identixone-token` | 0 | order witness (`inseparable`) |  | 4 (3) | 7 s |
| `identixone-version` | 0 | mechanism `env:IDENTIXONE_VERSION` | supported | 5 (4) | 7 s |
| `knack-parser-error` | 0 | order witness (`inseparable`) |  | 4 (3) | 34 s |
| `limitediterables-sleep` | 0 | order witness (`inseparable`) |  | 3 (2) | 12 s (rerun) |
| `ljson-delete` | 6 | mechanism `attr:test.test_ljson_disk:data` | **refused**: order witness only | 10 (8) | 31 s |
| `logx-plain-output` | 0 | order witness (`inseparable`) |  | 7 (6) | 9 s (rerun) |
| `metcli-met-request` | 0 | order witness (`inseparable`) |  | 5 (3) | 51 s |
| `multiindex-session-fixture` | 0 | order witness (`inseparable`) |  | 6 (5) | 33 s |
| `myr-base-shared-task` | 0 | order witness (`inseparable`) |  | 5 (4) | 34 s |
| `parse_it-envvar` | 0 | mechanism `env:TEST_ENV` | supported | 5 (4) | 12 s |
| `pydbvolve-load-config` | 0 | order witness (`inseparable`) |  | 6 (5) | 19 s |
| `pyMeterBus-debug` | 1 | mechanism `attr:meterbus.globals:g.debug` | supported | 10 (8) | 29 s |
| `scikit-hep-numpydataset` | 0 | order witness (`inseparable`) |  | 9 (8) | 55 s |
| `sqs-polling-session` | 0 | order witness (`inseparable`) |  | 6 (5) | 8 s (rerun) |
| `terrascan-failures` | 2 | mechanism `attr:terrascan.terrascan:jsonOutput` | supported | 7 (4) | 41 s |
| `tokendito-settings` | 0 | order witness (`inseparable`) |  | 8 (7) | 499 s |
| `vcdriver-config` | 1 | order witness (`inseparable`) |  | 9 (7) | 27 s |
| `wcraas_common-env` | 0 | order witness (`inseparable`) |  | 7 (6) | 14 s |
| `webssh-maxconn` | 6 | order witness (`inseparable`) |  | 12 (5) | 72 s |

Times are whole commands, measured by the shell. In total: 32 claims (10 mechanisms, 22 order witnesses), 247 replays,
0 model decisions, and 1,325 s, with a median of 23.5 s per job. tokendito's 499 s is mostly host sleep. Its command
started as the host went to sleep, and its job claimed its lease at 13:04:20 UTC, ten seconds after the host woke.

## Six jobs lost to host sleep, and rerun

The host, a laptop running on battery, slept 19 times during the run, between 09:36 and 13:04 UTC, for up to 17.6
minutes at a time. A job holds a 5-minute lease on its run. Six jobs were frozen in mid-replay through a sleep longer
than their lease: crom, epsagon, fissa, limitediterables, logx and sqs-polling. When the host woke, the ledger refused
to commit the replay under the expired lease (`STALE`), and the command exited with code 2.

This is the fencing rule working outside a test: a worker whose lease has expired cannot amend the ledger. No receipt
from those replays was used. In the first ledger, each lost attempt stays `dispatched`, charged at its worst case.

The declaration allows a rerun for an infrastructure failure, reported with the failed attempt. The six jobs were
rerun at the same commit, in a fresh ledger, with the host kept awake (13:06:59 to 13:09:32 UTC). Each found policy 3's
polluter and made the declared claim. [`lost.json`](lost.json) holds each lost attempt's exit status, time, message,
run ID and stale attempt key. In `jobs.json`, the rerun jobs are marked `"rerun": true`.

## What it shows

- **Observing reaches state the static reading cannot.** On the same 32 incidents, policy 3 explained 4 failures with
  a verified mechanism. Policy 4 explained 9. The 5 new ones are attribute handles. In django-hug, terrascan and
  pyMeterBus, the polluter changes the attribute inside a library call that the static reading does not follow
  ([#71](https://github.com/professor3333/OrderWitness/issues/71)).
- **It costs a replay on every incident.** The run took 247 replays, against 193 for policy 3: 28% more. 22 of the 32
  observing replays named nothing. Of the 21 attribute restores, 15 rescued nothing, 11 of them on epsagon and
  webssh.
- **A restore alone is not enough for a claim, and the verifier caught the one case where it was not.** On ljson the
  polluter changes two objects defined in `test/data.py`, and both test modules import them by name. That makes six
  names for two values.
  Restoring the victim module's binding rescues the victim. But the transfer arm cannot capture a binding in a module
  the polluter's own run never loads. The claim was refused, and the pair still stands as an order witness.
- **Known limit: a handle bound only in a module the polluter's run never imports cannot pass the transfer arm.**
  Today such a claim always ends as an order witness, and it fails closed. Letting the donor collect the victim's
  module too would need its own decision record.

## Signed

Each mechanism claim was written as a candidate (`ow investigate --candidate`). The independent verifier replayed each
one with a seed it drew itself: five arms of three trials each. It then signed the verdict ([signed/](signed/)):

| Incident | Handle | Seed | Verdict |
|:--|:--|:--:|:--|
| `chuda-verbose` | `attr:chuda.utils:DEFAULT_LOGGER_CONFIG` | 1121730554 | mechanism_supported |
| `clashogram-lang` | `env:LANG` | 1497528797 | mechanism_supported |
| `config-better-xdg-cache` | `env:XDG_CACHE_HOME` | 1672065129 | mechanism_supported |
| `crom-auto-id` | `attr:cromulent.model:factory.auto_id_type` | 374505070 | mechanism_supported |
| `django-hug-camelcase` | `attr:djhug.settings:Settings._Settings__shared_state` | 2060452906 | mechanism_supported |
| `identixone-version` | `env:IDENTIXONE_VERSION` | 1904230886 | mechanism_supported |
| `ljson-delete` | `attr:test.test_ljson_disk:data` | 840606055 | **order_witness_only**: transfer 3/3 invalid (`donor_invalid`) |
| `parse_it-envvar` | `env:TEST_ENV` | 1653383288 | mechanism_supported |
| `pyMeterBus-debug` | `attr:meterbus.globals:g.debug` | 1116064136 | mechanism_supported |
| `terrascan-failures` | `attr:terrascan.terrascan:jsonOutput` | 1989560179 | mechanism_supported |

Every supported verdict has all 15 arm outcomes: alone 3/3 pass, pair 3/3 target, restore 3/3 pass, sham 3/3 target,
transfer 3/3 target. `ow check` accepts all ten with the published [verifier key](../signed/verifier.pub). The
verifier ran under the owner's own account, with its own key but not yet its own operating-system identity
([#74](https://github.com/professor3333/OrderWitness/issues/74)).

## Records

- `fixed/`: each job's report.
- `jobs.json`: for each job, its exit status, time, run ID, image, source tree and policy hash, and whether it was a
  rerun; also the code commit (`930fc92`) and the prompt digests.
- `lost.json`: the six attempts lost to an expired lease.
- `signed/`: the ten candidates and their verdicts.

No model arm ran. A model is never offered the observe recipe. It could be asked to choose among observed handles,
but that is unmeasured.
