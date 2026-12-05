# Case study: identixone-python in its full repository (milestones 0 and 1)

Evidence labels: **[ACTUAL RESULT]** is a measurement made here. **[PUBLISHED]** is attributed to a source.
**[NOT YET TESTED]** marks what these runs do not establish.

## Summary

[PUBLISHED] iPFlakies records four order-dependent pairs in `identixone/identixone-python` at revision
`232e5dfcf98ebe91a3ed433a265be161ee965a5e` (release 0.1.6.3), in three fault families
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)). This is the second repository after
[parse_it](parse_it.md).

[ACTUAL RESULT, 2026-12-04] Replayed in its full repository inside isolated containers, on the project's own
Python 3.6 environment:

| Family | Polluter sets | Confirm (alone ×3, 14-test order ×3) | Order witness (×3) | Mechanism (5 arms ×3) |
|:--|:--|:--|:--|:--|
| API version | `IDENTIXONE_VERSION` | confirmed | established | **supported** |
| API token | `IDENTIXONE_TOKEN` | confirmed | established | refused by policy |
| environment helper | `IDENTIXONE_KEY` | confirmed | established | refused by policy |

Controls:
- The full suite passes 65 of 65 in pytest's natural order.
- For the API-version family, the unprefixed key `env:VERSION` gives only an order witness.

The second victim of the environment-helper polluter (`test_dict_environ_invalid_without_prefix`) also passed alone
and failed after the polluter, in a single run each. It belongs to the same fault family, so it has no incident of
its own. Reports are in [`results/milestone-0/identixone-python/`](../../results/milestone-0/identixone-python/)
and [`results/milestone-1/identixone-python/`](../../results/milestone-1/identixone-python/).

## Environment

- **Host:** macOS on Apple silicon. Containers run in OrbStack's Linux VM (aarch64), Docker Engine 29.8.2.
- **Isolation:** `ContainerRunner` ([ADR 0002](../decisions/0002-container-isolation-for-replays.md)).
- **Guest:** `python:3.6-slim@sha256:2cfebc27…` (Python 3.6.15) with pytest 5.2.1, as pinned in the project's
  `requirements.txt`, and requests 2.22.0, the release current when 0.1.6.3 shipped. Everything is hash-locked in
  [`recipes/identixone-python/`](../../recipes/identixone-python/). Local image ID `sha256:f3636703…`.
- **Source:** MIT-licensed, verified against the recipe's tree digest over 93 files, and not redistributed.

## What happened, step by step

1. **Dataset.** Both iPFlakies CSVs were downloaded from Zenodo and matched the MD5 digests recorded in the
   blueprint. The four identixone-python rows give exact victim and polluter node IDs.
2. **Environment.** The project's CI ran `tox` on Python 3.5 and 3.6, with `PYTHONPATH` set to the project root.
   The guest uses Python 3.6, and pytest's root-directory handling supplies the same import path. The tests mock
   every HTTP call, so they run with networking disabled. Unlike parse_it, no environment variable was needed: all
   65 tests passed in natural order on the first run.
3. **The recorder on Python 3.6.** This was the first time the recorder actually ran under Python 3.6 rather than
   only passing a grammar check. It worked unchanged: collection, a full run, and every intervention.
4. **Why the project's CI stayed green.** As in parse_it, pytest runs `unittest` methods alphabetically, and every
   victim sorts before its polluter.
5. **Incidents.** One reconstructed incident per fault family. Each samples twelve unrelated tests, excluding the
   other recorded victims so that a known order-dependent test cannot spoil the replay. Each uses its own seed (301,
   302, 303) so the orders are not correlated, and places the polluter at a random position (3, 8 and 6).
6. **Confirmation and witness.** For every family, the victim passed alone 3/3. Its 14-test order failed with the
   target signature 3/3, with every predecessor passing cleanly. Polluter then victim failed with the target 3/3.
7. **Mechanism.** For the API-version family, `ow verify` held on all five arms for `env:IDENTIXONE_VERSION`:
   - restoring the key's pre-session state rescued the victim 3/3;
   - a sham restore of the placebo key did not, 3/3;
   - transferring a fresh donor's `IDENTIXONE_VERSION` into a clean victim broke it 3/3.

   The control `env:VERSION` gave order witness only. The library's helper reads only prefixed keys, and the
   verifier agreed.
8. **Policy refusals.** The other two families' keys are `IDENTIXONE_TOKEN` and `IDENTIXONE_KEY`. Both match the
   credential denylist, so `ow verify` refuses them with exit status 2 before running anything. The values the tests
   set are harmless, but the names are exactly what real secrets are called, and the policy denies by default. Their
   order witnesses stand; their mechanisms stay unverified. The refusals are recorded verbatim in
   [`policy-refusals.txt`](../../results/milestone-1/identixone-python/policy-refusals.txt).
9. **A usability fix.** Recording those refusals showed the CLI printing pydantic's raw error dump. It now prints
   one concise reason per problem.

## Finding the polluters automatically

[ACTUAL RESULT, 2026-12-04] Given only each incident's 14-test captured order, `ow search` found the recorded
polluter for all three families without seeing the dataset's labels
([ADR 0004](../decisions/0004-order-preserving-polluter-search.md)):

| Family | Polluter found | Replays used (budget 24) |
|:--|:--|:--:|
| API version | `test_version_get_from_environ` | 8 |
| API token | `test_token_get_from_environ` | 8 |
| environment helper | `test_os_environ_valid_var` | 7 |

Each search took about 3 to 4 s in containers. The reports are in
[`results/search/`](../../results/search/).

Ranked search ([ADR 0007](../decisions/0007-ranked-polluter-search.md)) found the same three polluters in **3
replays each**. The token family has a decoy that ranks below the real polluter: `test_os_environ_valid_var` changes
the environment through a computed key (score 2), while `test_token_get_from_environ` writes the literal key
`IDENTIXONE_TOKEN` (score 3). The reports are in [`results/search-ranked/`](../../results/search-ranked/).

## Signed by the independent verifier

[ACTUAL RESULT, 2026-12-05] `ow-verifier` replayed the version family from a frozen candidate, with a schedule seed
it chose itself (856075591). It signed **mechanism supported** for `env:IDENTIXONE_VERSION`, and **order witness
only** for the `env:VERSION` control. The verdicts and the public key that checks them are in
[`results/signed/`](../../results/signed/). Their evidence bundles in [`results/bundles/`](../../results/bundles/)
both reproduced when replayed offline.

## Reproduce

```bash
# Fetch and verify the source and build the guest image: see recipes/identixone-python/README.md.
P=workspaces/identixone-python
IMG=orderwitness-guest:identixone-232e5df
API=tests/api/test_api_client.py::TestAPIClient

ow collect --project $P --container $IMG
ow confirm --project $P --incident benchmark/public/identixone-version.json --container $IMG
ow search  --project $P --incident benchmark/public/identixone-version.json --container $IMG
ow witness --project $P --incident benchmark/public/identixone-version.json \
  --polluter $API::test_version_get_from_environ --container $IMG
ow verify  --project $P --incident benchmark/public/identixone-version.json \
  --polluter $API::test_version_get_from_environ --handle env:IDENTIXONE_VERSION --container $IMG
```

The token and environment-helper incidents replay the same way with their own manifests and polluters.

## What this does not establish

- [NOT YET TESTED] **Mechanisms behind credential-like keys.** Verifying them would need an explicit, reviewed
  allowlist entry. Relaxing the denylist is not the answer.
- **Separation by operating-system account.** The version verdicts are signed by the independent verifier, but
  it ran as the same user as the controller on the development machine (uid 501).
- [NOT YET TESTED] **Other architectures.** Only aarch64 was measured.
- **Captured incidents.** The orders are reconstructed around known pairs.
- **Evaluation value.** These are disclosed, historical examples graded HIGH contamination: demo and development
  cases only.
