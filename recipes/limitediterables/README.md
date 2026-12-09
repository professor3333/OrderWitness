# Recipe: limitediterables at 3ce3bc2

A reviewed, reproducible guest environment for `Poogles/limitediterables` at revision `3ce3bc28d5c4092db3d5499ad60339c007f4c0e0`. iPFlakies records
three victims with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 55 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=3ce3bc28d5c4092db3d5499ad60339c007f4c0e0
mkdir -p workspaces && cd workspaces
curl -fsSL -o limitediterables.tar.gz "https://codeload.github.com/Poogles/limitediterables/tar.gz/$rev"
mkdir limitediterables && tar -xzf limitediterables.tar.gz -C limitediterables --strip-components=1
cd limitediterables && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 579af5ab4470ef9d1bbb158375fcebc2c34e8a2b266c77281b49f4983af1ef85
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:limitediterables-3ce3bc2 recipes/limitediterables
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the only version Travis runs.
- **pytest 7.0.1**: Travis installs pytest unpinned.
- **Requirements**: none; the tests use only the standard library and the package.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
