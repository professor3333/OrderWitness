# Recipe: logx at c53fabb

A reviewed, reproducible guest environment for `djrobstep/logx` at revision `c53fabbc160fb8d70fa878684ea36f0c22fd5caa`. iPFlakies records
three victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 36 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is declared as the Unlicense in its `pyproject.toml` (the repository has no license file). Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=c53fabbc160fb8d70fa878684ea36f0c22fd5caa
mkdir -p workspaces && cd workspaces
curl -fsSL -o logx.tar.gz "https://codeload.github.com/djrobstep/logx/tar.gz/$rev"
mkdir logx && tar -xzf logx.tar.gz -C logx --strip-components=1
cd logx && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 16b6208d8121b304772bbb2b63144575a400a5df5e042b8fcc80151d0296b508
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:logx-c53fabb recipes/logx
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the project's CircleCI image (`circleci/python:3.8.1`); tox lists 3.6.
- **pytest 5.3.2**: the `poetry.lock` pin for Python 3.8.
- **Requirements**: the `poetry.lock` pins of the dependencies, `pyyaml` 5.3 and `logging-tree` 1.8. The development tools are not installed; `pytest-xdist` would reorder the controlled test order.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
