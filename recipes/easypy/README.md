# Recipe: easypy at 9501c3e

A reviewed, reproducible guest environment for `weka-io/easypy` at revision `9501c3ee03dcb1630e58cbb73b1647056907bcea`. iPFlakies records
several victims, each with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 14 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is BSD-3-Clause licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=9501c3ee03dcb1630e58cbb73b1647056907bcea
mkdir -p workspaces && cd workspaces
curl -fsSL -o easypy.tar.gz "https://codeload.github.com/weka-io/easypy/tar.gz/$rev"
mkdir easypy && tar -xzf easypy.tar.gz -C easypy --strip-components=1
cd easypy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 3d08b38937b880a25b2240d53c29a06e364015b3a0bc4b25b85e66986d61fc39
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:easypy-9501c3e recipes/easypy
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (Travis tests 3.4 to 3.8).
- **pytest 7.0.1**: the project does not pin pytest.
- **Requirements**: from the Travis setup, `gevent` and `PyYaml`. `pytest-random-order` is left out because it would reorder the controlled test order; the Sphinx tools are not installed.
- **Environment**: `TZ=Asia/Jerusalem`, as the project's CI sets for its log-parsing test. `GEVENT` is unset, as in CI's `GEVENT=false` variant. The incident records the variable.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
