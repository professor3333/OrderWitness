# Recipe: pydbvolve at e18bb8c

A reviewed, reproducible guest environment for `Teamworksapp/pydbvolve` at revision `e18bb8cf98997c52de0cf30a8e106c480ba0bb57`. iPFlakies records
two victims, each with forty recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 21 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=e18bb8cf98997c52de0cf30a8e106c480ba0bb57
mkdir -p workspaces && cd workspaces
curl -fsSL -o pydbvolve.tar.gz "https://codeload.github.com/Teamworksapp/pydbvolve/tar.gz/$rev"
mkdir pydbvolve && tar -xzf pydbvolve.tar.gz -C pydbvolve --strip-components=1
cd pydbvolve && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 29486ec354d63094b298962543e7d77d23ef6a9b5067e602139cc7c674dc4796
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pydbvolve-e18bb8c recipes/pydbvolve
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (Travis tests 3.5 and 3.6; the classifier says 3.5).
- **pytest 7.0.1**: the project does not pin pytest.
- **Requirements**: the project has no install requirements. `bcrypt`, which Travis installs and one test imports.
- **Collection**: limited to `tests/unittests`, the directory Travis runs (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
