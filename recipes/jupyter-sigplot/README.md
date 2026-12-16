# Recipe: jupyter-sigplot at 498cda8

A reviewed, reproducible guest environment for `LGSInnovations/jupyter-sigplot` at revision `498cda8f3648282cba84745d97e8973d2a02ed89`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 71 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=498cda8f3648282cba84745d97e8973d2a02ed89
mkdir -p workspaces && cd workspaces
curl -fsSL -o jupyter-sigplot.tar.gz "https://codeload.github.com/LGSInnovations/jupyter-sigplot/tar.gz/$rev"
mkdir jupyter-sigplot && tar -xzf jupyter-sigplot.tar.gz -C jupyter-sigplot --strip-components=1
cd jupyter-sigplot && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 3c1bb95c24f09484a157d5e3d6582cbd34f42f8ae57bff4da502856bc316b543
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:jupyter-sigplot-498cda8 recipes/jupyter-sigplot
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (its CI matrix goes to 3.8).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `requirements.txt`'s `ipython`, `notebook`, `numpy`, `requests`, `ipywidgets`, `traitlets` and `six`, and `mock` from `requirements-dev.txt`. The `typing` backport is not installed: on Python 3.8 the import loads the standard library's module, and pip refuses the backport's release at the cutoff. `coverage`, `flake8`, `pytest-cov` and `pytest-runner`, which the tests never import, are not installed.
- **Collection**: limited to `test`, as `pytest.ini`'s `testpaths` (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
