# Recipe: PySyncDroid at 9a217a5

A reviewed, reproducible guest environment for `DusanMadar/PySyncDroid` at revision `9a217a54f4286af8e7505c184eb2a6775f52d815`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 80 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=9a217a54f4286af8e7505c184eb2a6775f52d815
mkdir -p workspaces && cd workspaces
curl -fsSL -o PySyncDroid.tar.gz "https://codeload.github.com/DusanMadar/PySyncDroid/tar.gz/$rev"
mkdir PySyncDroid && tar -xzf PySyncDroid.tar.gz -C PySyncDroid --strip-components=1
cd PySyncDroid && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect cc175844848b1f8cb3354402fac11dfa573a24e039cb41ea70d79ccd120970fc
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:PySyncDroid-9a217a5 recipes/PySyncDroid
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the one version Travis runs.
- **pytest 7.0.1**: the project pins none; its suite is `unittest`.
- **Requirements**: none beyond pytest; the project has no install requirements. `coverage` (its `tests_require`) and `coveralls`, which the tests never import, are not installed. Travis also installs the `gvfs` system packages; the guest has none.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
