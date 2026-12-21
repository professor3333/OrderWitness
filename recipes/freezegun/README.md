# Recipe: freezegun at b46da78

A reviewed, reproducible guest environment for `spulec/freezegun` at revision
`b46da782a7a051081fd51577749cfc0074db0cc6`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
141 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=b46da782a7a051081fd51577749cfc0074db0cc6
mkdir -p workspaces && cd workspaces
curl -fsSL -o freezegun.tar.gz "https://codeload.github.com/spulec/freezegun/tar.gz/$rev"
mkdir freezegun && tar -xzf freezegun.tar.gz -C freezegun --strip-components=1
cd freezegun && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 62bc5d4dfbd8739dbb736d892fe17d0edce65f449284e93bcc51ebb380ef1b65
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:freezegun-b46da78 recipes/freezegun
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (Travis and tox).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirement `python-dateutil`, and `maya`, which `requirements.txt` installs for Python 3.7 and later and the tests import. Travis installs `pytest-coverage` and `coveralls` only to report coverage, so they are not installed. The package imports `pymysql` only if it is present; no file declares it, so it is not installed.
- **linux/amd64**: the arm64 build failed: `backports.zoneinfo`, which `maya` needs through `tzlocal`, has no arm64 wheel for Python 3.8, and its source build needs a C compiler. The protocol's one amd64 retry built it, so the image runs under emulation on arm64 hardware.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
