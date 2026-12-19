# Recipe: qgrid at 877b420

A reviewed, reproducible guest environment for `quantopian/qgrid` at revision
`877b420d3bd83297bbcc97202b914001a85afff2`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
113 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=877b420d3bd83297bbcc97202b914001a85afff2
mkdir -p workspaces && cd workspaces
curl -fsSL -o qgrid.tar.gz "https://codeload.github.com/quantopian/qgrid/tar.gz/$rev"
mkdir qgrid && tar -xzf qgrid.tar.gz -C qgrid --strip-components=1
cd qgrid && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 2fbabd2f7d6e4b738cc6d313320e8c2f55048c59ff89e358c4aa72d2e323c193
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:qgrid-877b420 recipes/qgrid
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (its GitHub workflow).
- **pytest 7.0.1**: the project pins none.
- **`pandas` 1.0.1 and `numpy` 1.18.1**: the exact versions its workflow installs on Python 3.8, which count as the project's pins ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **Other requirements**: `notebook` and `ipywidgets` from `requirements.txt`. `flake8` only lints, so it is not installed.
- **linux/amd64**: `numpy` 1.18.1 has no arm64 wheel, and building it from source failed in the guest, so the protocol's one amd64 retry built the image.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
