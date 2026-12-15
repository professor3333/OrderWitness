# Recipe: engfmt at b908ef6

A reviewed, reproducible guest environment for `kenkundert/engfmt` at revision `b908ef69aa7941e561019e24f969703f3234753b`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 61 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is GPL-3.0-or-later. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=b908ef69aa7941e561019e24f969703f3234753b
mkdir -p workspaces && cd workspaces
curl -fsSL -o engfmt.tar.gz "https://codeload.github.com/kenkundert/engfmt/tar.gz/$rev"
mkdir engfmt && tar -xzf engfmt.tar.gz -C engfmt --strip-components=1
cd engfmt && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 93a8a5d452f7c8bb9751b551639c07b96418b01e0a074a988cce002ca8d631d3
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:engfmt-b908ef6 recipes/engfmt
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (classifiers and Travis go to 3.6).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirement `six`.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
