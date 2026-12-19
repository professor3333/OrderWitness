# Recipe: rxpy-backpressure at b1a7bdd

A reviewed, reproducible guest environment for `daliclass/rxpy-backpressure` at revision
`b1a7bddfb370884135d6f2e7d9a3dd332a90d7cc`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
32 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=b1a7bddfb370884135d6f2e7d9a3dd332a90d7cc
mkdir -p workspaces && cd workspaces
curl -fsSL -o rxpy-backpressure.tar.gz "https://codeload.github.com/daliclass/rxpy-backpressure/tar.gz/$rev"
mkdir rxpy-backpressure && tar -xzf rxpy-backpressure.tar.gz -C rxpy-backpressure --strip-components=1
cd rxpy-backpressure && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect f2f840f058bed9f1175a995afa7e08689f33977529d53f82b0d5ecf9e059e9c0
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:rxpy-backpressure-b1a7bdd recipes/rxpy-backpressure
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the classifiers, tox, the CI and `python_requires` declare no version ([ADR
  0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **pytest 7.0.1**: the project pins none.
- **No requirements**: the tests import only the package and the standard library.
- **Slow tests**: they sleep. A 14-test order takes close to the limit of 15 seconds, which is why screening could not
  confirm one.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
