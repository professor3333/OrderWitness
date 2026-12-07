# Recipe: chuda at bd4d30c

A reviewed, reproducible guest environment for `Varkal/chuda` at revision `bd4d30c0f809d5349752ab2f322f30b01ab6b4a4`. iPFlakies records
one victim with two polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 16 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=bd4d30c0f809d5349752ab2f322f30b01ab6b4a4
mkdir -p workspaces && cd workspaces
curl -fsSL -o chuda.tar.gz "https://codeload.github.com/Varkal/chuda/tar.gz/$rev"
mkdir chuda && tar -xzf chuda.tar.gz -C chuda --strip-components=1
cd chuda && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect ba5ec6b2c27189f8e769b32f417348786de9e463ab23800f5582b7a65c1240db
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:chuda-bd4d30c recipes/chuda
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the project's CI image (`circleci/python:3.7.0`); `setup.py` declares only Python 3.
- **pytest 5.0.1**: the project's pin in `Pipfile.lock`.
- **Requirements**: the `Pipfile.lock` pins of what the code and tests use: `crayons` (the install requirement), `PyYAML` (loaded on demand for YAML configuration) and `pytest-mock` (the tests use `mocker`). `delegator.py`, the documentation tools, linters and coverage are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
