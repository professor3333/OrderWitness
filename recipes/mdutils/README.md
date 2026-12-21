# Recipe: mdutils at 2ef859e

A reviewed, reproducible guest environment for `didix21/mdutils` at revision
`2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb`. iPFlakies records 8 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
134 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb
mkdir -p workspaces && cd workspaces
curl -fsSL -o mdutils.tar.gz "https://codeload.github.com/didix21/mdutils/tar.gz/$rev"
mkdir mdutils && tar -xzf mdutils.tar.gz -C mdutils --strip-components=1
cd mdutils && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect ba40cb8dd74bbcfbd18b2d54ebaab634bce46e07e46def05de28037ced41efb4
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:mdutils-2ef859e recipes/mdutils
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers and Travis).
- **pytest 7.0.1**: the project pins none.
- **No other requirements**: neither the package nor its tests import anything outside the standard library. Travis installs `coverage` and `coveralls` only to report coverage, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
