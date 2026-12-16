# Recipe: python-httpproblem at 0b08139

A reviewed, reproducible guest environment for `cbornet/python-httpproblem` at revision `0b08139277e9cba02339eeb0996c0910d047274a`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 75 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=0b08139277e9cba02339eeb0996c0910d047274a
mkdir -p workspaces && cd workspaces
curl -fsSL -o python-httpproblem.tar.gz "https://codeload.github.com/cbornet/python-httpproblem/tar.gz/$rev"
mkdir python-httpproblem && tar -xzf python-httpproblem.tar.gz -C python-httpproblem --strip-components=1
cd python-httpproblem && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 5363e78291717462697e7e7275bf986156d08a26ad97a93a9e5c9bb51b48b319
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:python-httpproblem-0b08139 recipes/python-httpproblem
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (tox and Travis).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: none beyond pytest; the project has no install requirements. `pytest-cov`, which the tests never import, is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
