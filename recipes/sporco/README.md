# Recipe: sporco at efd9237

A reviewed, reproducible guest environment for `bwohlberg/sporco` at revision `efd9237ec0d254e2ff630ad0ac17eb8dc566c586`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 62 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is BSD-3-Clause. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=efd9237ec0d254e2ff630ad0ac17eb8dc566c586
mkdir -p workspaces && cd workspaces
curl -fsSL -o sporco.tar.gz "https://codeload.github.com/bwohlberg/sporco/tar.gz/$rev"
mkdir sporco && tar -xzf sporco.tar.gz -C sporco --strip-components=1
cd sporco && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 9ffe239cb3b177ffc915e3da7e6a129377ffccfec2a81c6a507742d09b608201
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:sporco-efd9237 recipes/sporco
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (Travis goes to 3.8).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirements `future`, `numpy`, `scipy`, `imageio`, `matplotlib` and `pyfftw`. `pytest-runner`, a setup hook the tests never import, is not installed.
- **Collection**: limited to `tests`, as `pytest.ini`'s `testpaths` (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
