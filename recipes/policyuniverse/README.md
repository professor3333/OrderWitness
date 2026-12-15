# Recipe: policyuniverse at b633e57

A reviewed, reproducible guest environment for `Netflix-Skunkworks/policyuniverse` at revision `b633e572ecdba45d70398ac034fb44e0e4e7dbf8`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 69 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=b633e572ecdba45d70398ac034fb44e0e4e7dbf8
mkdir -p workspaces && cd workspaces
curl -fsSL -o policyuniverse.tar.gz "https://codeload.github.com/Netflix-Skunkworks/policyuniverse/tar.gz/$rev"
mkdir policyuniverse && tar -xzf policyuniverse.tar.gz -C policyuniverse --strip-components=1
cd policyuniverse && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 11addaabcce601e6a7ac91fd6ef7caba2429a0e63ac6e5f37a3e7b88231a1602
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:policyuniverse-b633e57 recipes/policyuniverse
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the CI matrix goes to 3.8).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: none beyond pytest; the project has no install requirements. `coveralls`, which the tests never import, is not installed.
- **Collection**: limited to `policyuniverse/tests/test_expander_minimizer.py`, since the CI runs pytest one file at a time (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
