# Recipe: ljson at 1d3dc13

A reviewed, reproducible guest environment for `daknuett/ljson` at revision `1d3dc13001d9d2f61bcfbf9d5c5b16d44fb8076e`. iPFlakies records
several victims, each with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 12 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is AGPL-3.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=1d3dc13001d9d2f61bcfbf9d5c5b16d44fb8076e
mkdir -p workspaces && cd workspaces
curl -fsSL -o ljson.tar.gz "https://codeload.github.com/daknuett/ljson/tar.gz/$rev"
mkdir ljson && tar -xzf ljson.tar.gz -C ljson --strip-components=1
cd ljson && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 0240a436c80890d5521e20c847ebfea309cd81692945848bda9c43ecdd887411
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:ljson-1d3dc13 recipes/ljson
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (Travis tests 3.4, 3.5 and 3.6).
- **pytest 7.0.1**: the project does not pin pytest, so the release current at the dataset's publication.
- **Requirements**: the project has no install requirements. From the Travis setup, `pytest-benchmark`, whose fixture four tests use. `pytest-cov` and the Sphinx documentation tools are not installed: no test uses them.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
