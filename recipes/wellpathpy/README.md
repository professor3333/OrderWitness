# Recipe: wellpathpy at f29b14a

A reviewed, reproducible guest environment for `Zabamund/wellpathpy` at revision
`f29b14a9a1c46e77ea98b141e3cdc43674654ea2`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
129 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is LGPL-3.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=f29b14a9a1c46e77ea98b141e3cdc43674654ea2
mkdir -p workspaces && cd workspaces
curl -fsSL -o wellpathpy.tar.gz "https://codeload.github.com/Zabamund/wellpathpy/tar.gz/$rev"
mkdir wellpathpy && tar -xzf wellpathpy.tar.gz -C wellpathpy --strip-components=1
cd wellpathpy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 2d0a17c6123a381309ca78894abd35a0a415cf4ad6d4a4af3e82bdd168306644
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:wellpathpy-f29b14a recipes/wellpathpy
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `numpy`, `pandas`, `pint`, `scipy` and `hypothesis` from `setup.py` and `requirements-dev.txt`, and `setuptools`, whose `pkg_resources` the package imports. `setuptools-scm` and `pytest-runner` only serve `setup.py`, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
