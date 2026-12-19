# Recipe: wopmars at 33680f9

A reviewed, reproducible guest environment for `aitgon/wopmars` at revision
`33680f94163d82ce43557cf7f87a5f9ead496fdc`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
11 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=33680f94163d82ce43557cf7f87a5f9ead496fdc
mkdir -p workspaces && cd workspaces
curl -fsSL -o wopmars.tar.gz "https://codeload.github.com/aitgon/wopmars/tar.gz/$rev"
mkdir wopmars && tar -xzf wopmars.tar.gz -C wopmars --strip-components=1
cd wopmars && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 7af1637cd0aa18717acc2a558b3d630dcb5c01edbef113c0e3178430cd5a6165
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:wopmars-33680f9 recipes/wopmars
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers and the CI).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirements in `requirements.txt`, at its pins. `coverage` only reports coverage, and
  `pygraphviz` is an optional extra, so they are not installed.
- **Slow tests**: the replayed order takes about 6 seconds on the development machine, against a limit of 15.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
