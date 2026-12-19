# Recipe: pyTrnsysType at 6cf552e

A reviewed, reproducible guest environment for `samuelduchesne/pyTrnsysType` at revision
`6cf552e4ccd66f7b728e84654e580befe2061114`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
41 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=6cf552e4ccd66f7b728e84654e580befe2061114
mkdir -p workspaces && cd workspaces
curl -fsSL -o pyTrnsysType.tar.gz "https://codeload.github.com/samuelduchesne/pyTrnsysType/tar.gz/$rev"
mkdir pyTrnsysType && tar -xzf pyTrnsysType.tar.gz -C pyTrnsysType --strip-components=1
cd pyTrnsysType && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect c1f25ddd7b43d97c1d6885145b4c3caae5b38648afbf0c4254a27e5c9bdf22e4
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pyTrnsysType-6cf552e recipes/pyTrnsysType
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate control` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the CI creates an unversioned `python=3` environment, which counts as nothing declared ([ADR
  0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `requirements.txt`, and `mock` and `networkx` from `requirements-dev.txt`, which the tests import.
  The coverage and Sphinx tools are not installed. `environment.yml` is a conda export for Windows that the CI does
  not use, so it is not a lock.
- **Collection** is limited to `tests`.
- **linux/amd64**: shapely 1.8.1.post1 has no arm64 wheel, and its source build installs without the GEOS library, so
  the test modules fail to import.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
