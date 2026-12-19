# Recipe: HARK at c9138af

A reviewed, reproducible guest environment for `econ-ark/HARK` at revision
`c9138af45fd0a0d97c718c8558f3ea8d9f2ae820`. iPFlakies records 3 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
124 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=c9138af45fd0a0d97c718c8558f3ea8d9f2ae820
mkdir -p workspaces && cd workspaces
curl -fsSL -o HARK.tar.gz "https://codeload.github.com/econ-ark/HARK/tar.gz/$rev"
mkdir HARK && tar -xzf HARK.tar.gz -C HARK --strip-components=1
cd HARK && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect dca9d772f4a1c87fc0814be09ed3d388dcea2d60aabbaa4efdf54af9a528e6dc
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:HARK-c9138af recipes/HARK
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers, Travis and its GitHub workflow).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirements `numpy`, `matplotlib`, `scipy`, `dill` and `joblib`. The rest of `requirements.txt` builds documentation, lints or serves the notebooks, and neither the tests nor the package's modules import it on loading, so it is not installed.
- **Slow tests**: the replayed order takes about 8 seconds on the development machine, against a limit of 15.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
