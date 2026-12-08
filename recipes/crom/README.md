# Recipe: crom at 98bb6be

A reviewed, reproducible guest environment for `thegetty/crom` at revision `98bb6be4e32b4c81eb7e0b5e841a915b015abaf0`. iPFlakies records
many victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 37 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is Apache-2.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=98bb6be4e32b4c81eb7e0b5e841a915b015abaf0
mkdir -p workspaces && cd workspaces
curl -fsSL -o crom.tar.gz "https://codeload.github.com/thegetty/crom/tar.gz/$rev"
mkdir crom && tar -xzf crom.tar.gz -C crom --strip-components=1
cd crom && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 4bef2b13fe7c276a370e5f193336644c79dfd24f14b717524cfc4fdc0ef0a104
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:crom-98bb6be recipes/crom
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project's CI runs (Travis 2.7 to 3.8, CircleCI 3.8).
- **pytest 7.0.1**: the project runs `setup.py test` and does not pin pytest.
- **Requirements**: none on Python 3. `ordereddict` is a Python 2 fallback import and `coveralls` reports coverage; neither is installed.
- **Collection**: limited to `tests` (`ow-curate draft --path`), the test suite `setup.py` names.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
