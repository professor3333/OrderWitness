# Recipe: coinbase-commerce-python at d306fc5

A reviewed, reproducible guest environment for `coinbase/coinbase-commerce-python` at revision `d306fc562309edb909c8ace501c63327a7635975`. iPFlakies records
eight victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 26 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is Apache-2.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=d306fc562309edb909c8ace501c63327a7635975
mkdir -p workspaces && cd workspaces
curl -fsSL -o coinbase-commerce-python.tar.gz "https://codeload.github.com/coinbase/coinbase-commerce-python/tar.gz/$rev"
mkdir coinbase-commerce-python && tar -xzf coinbase-commerce-python.tar.gz -C coinbase-commerce-python --strip-components=1
cd coinbase-commerce-python && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect b5a10b24714a0359cd31ae15880f075f102129fc0eca6da61179c0ba326dc7cd
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:coinbase-commerce-python-d306fc5 recipes/coinbase-commerce-python
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the classifiers declare (tox stops at 3.6).
- **pytest 7.0.1**: the project runs its tests with nose and does not pin pytest.
- **Requirements**: the install requirements (`requests`, `six`) and `mock` from `tests_require`, which the tests import. `coverage`, `unittest2`, `nose` and `flake8` are not installed: no test imports them.
- **Collection**: limited to `tests`, the directory tox runs (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
