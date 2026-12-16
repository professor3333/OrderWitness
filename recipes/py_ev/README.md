# Recipe: py_ev at 0a2d482

A reviewed, reproducible guest environment for `JBielan/py_ev` at revision `0a2d48235b8ff2268254c151a179a2ece40cbd37`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 97 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=0a2d48235b8ff2268254c151a179a2ece40cbd37
mkdir -p workspaces && cd workspaces
curl -fsSL -o py_ev.tar.gz "https://codeload.github.com/JBielan/py_ev/tar.gz/$rev"
mkdir py_ev && tar -xzf py_ev.tar.gz -C py_ev --strip-components=1
cd py_ev && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 2e60dbc991210000c8776d11bf1a482786ae7a5ebdc91d2f536631970361dc6d
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:py_ev-0a2d482 recipes/py_ev
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the one version Travis runs.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: none beyond pytest; the project has no install requirements. `pytest-cov` (in its `tests_require`) and `codecov`, which Travis installs for coverage and the tests never import, are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
