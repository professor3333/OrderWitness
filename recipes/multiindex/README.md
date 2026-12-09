# Recipe: multiindex at b631e60

A reviewed, reproducible guest environment for `sushobhit27/multiindex` at revision `b631e60bd47558eca9067a0dc87f0e713cddc6f2`. iPFlakies records
three victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 56 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=b631e60bd47558eca9067a0dc87f0e713cddc6f2
mkdir -p workspaces && cd workspaces
curl -fsSL -o multiindex.tar.gz "https://codeload.github.com/sushobhit27/multiindex/tar.gz/$rev"
mkdir multiindex && tar -xzf multiindex.tar.gz -C multiindex --strip-components=1
cd multiindex && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 2549955ae0bb368816bdd2dce8d4083b0b2a34692776a84a9a7cb78cc259fdb9
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:multiindex-b631e60 recipes/multiindex
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (classifiers and tox go to 3.6).
- **pytest 7.0.1**: tox installs pytest unpinned.
- **Requirements**: none; the tests use only the standard library, pytest and the package.
- **Collection**: limited to `multiindex/tests` (`ow-curate draft --path`), as tox runs it.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
