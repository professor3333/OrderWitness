# Recipe: impedance.py at d1019c1

A reviewed, reproducible guest environment for `ECSHackWeek/impedance.py` at revision `d1019c161be9e967ae227117b72acae4351e198f`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 70 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=d1019c161be9e967ae227117b72acae4351e198f
mkdir -p workspaces && cd workspaces
curl -fsSL -o impedance.py.tar.gz "https://codeload.github.com/ECSHackWeek/impedance.py/tar.gz/$rev"
mkdir impedance.py && tar -xzf impedance.py.tar.gz -C impedance.py --strip-components=1
cd impedance.py && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 8834fc119648ce8e4914af2742bca7aff9290e88b15fc42c07d89f96a06342bf
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:impedance.py-d1019c1 recipes/impedance.py
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the one version Travis runs (`python_requires ~=3.6`).
- **pytest 7.0.1**: `requirements.txt` asks only for `pytest>=4.6`.
- **Requirements**: the install requirements `altair`, `matplotlib`, `numpy` and `scipy`. The documentation tools `numpydoc` and `nbsphinx` and the CI tools `pytest-cov`, `coverage`, `coveralls`, `flake8` and `nose`, which the tests never import, are not installed.
- **linux/amd64**: `matplotlib`, `pandas` and `pyrsistent` have no arm64 wheels for Python 3.6, and the slim image has no compiler.
- **Collection**: limited to `impedance/tests`, as in Travis (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
