# Recipe: OccamTools at 26c4770

A reviewed, reproducible guest environment for `mortele/OccamTools` at revision
`26c47709f6b870c89403f03ade0950de9f301639`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
138 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is GPL-3.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=26c47709f6b870c89403f03ade0950de9f301639
mkdir -p workspaces && cd workspaces
curl -fsSL -o OccamTools.tar.gz "https://codeload.github.com/mortele/OccamTools/tar.gz/$rev"
mkdir OccamTools && tar -xzf OccamTools.tar.gz -C OccamTools --strip-components=1
cd OccamTools && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 39491968178d6f9b53eb38c62e2ed05da57f5cb4fab00bad0b82efb00d1c4456
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:OccamTools-26c4770 recipes/OccamTools
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers and tox; Travis's `3.8-dev` names the same release).
- **pytest 7.0.1**: the project only asks for 4.3.0 or later.
- **Requirements**: the install requirements `numpy` and `tqdm`, and `pytest-cov`, `flake8` and `coverage`, which are install requirements too, although nothing imports them. `setuptools-scm` only computes the version in `setup.py`, and Travis installs `codecov` and `codacy-coverage` only to upload coverage, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
