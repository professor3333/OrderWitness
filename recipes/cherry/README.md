# Recipe: cherry at bc6ae1f

A reviewed, reproducible guest environment for `Windsooon/cherry` at revision
`bc6ae1f0284d837fb95279098538530312313534`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
34 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=bc6ae1f0284d837fb95279098538530312313534
mkdir -p workspaces && cd workspaces
curl -fsSL -o cherry.tar.gz "https://codeload.github.com/Windsooon/cherry/tar.gz/$rev"
mkdir cherry && tar -xzf cherry.tar.gz -C cherry --strip-components=1
cd cherry && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 1e7e75612c66afff5f634ca2abac854b1e10bc47c53ee473d551858b8129ccab
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:cherry-bc6ae1f recipes/cherry
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate control` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the pins of the frozen `requirements.txt` for what the code and the tests import. Its other
  entries are never imported, so they are not installed.
- **linux/amd64**: matplotlib 3.2.2 has no arm64 wheel, and its source build fails.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
