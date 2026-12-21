# Recipe: elemental at ca570c9

A reviewed, reproducible guest environment for `cbsinteractive/elemental` at revision
`ca570c9f5fc43e20a4db23fc0137380f87be63f0`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
132 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project declares the MIT license in its `setup.py`; the repository holds no license file. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=ca570c9f5fc43e20a4db23fc0137380f87be63f0
mkdir -p workspaces && cd workspaces
curl -fsSL -o elemental.tar.gz "https://codeload.github.com/cbsinteractive/elemental/tar.gz/$rev"
mkdir elemental && tar -xzf elemental.tar.gz -C elemental --strip-components=1
cd elemental && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 4dee0d0feb2385c93dbbbfc9792d8ccad2c38602763c505848b2c5453ff48cb9
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:elemental-ca570c9 recipes/elemental
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the only version the project declares (its CircleCI image, `circleci/python:3.6.4`).
- **pytest 5.4.2**: pinned by `requirements.txt`.
- **Requirements**: every pin of `requirements.txt`, which `setup.py` reads as the install requirements, Flask, Flask-RESTful, flake8 and pytest-cov among them. `codecov` is left out: no release of it before the cutoff remains on PyPI, and nothing imports it ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
