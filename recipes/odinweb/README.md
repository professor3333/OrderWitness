# Recipe: odinweb at 1984241

A reviewed, reproducible guest environment for `python-odin/odinweb` at revision
`198424133584acc18cb41c8d18d91f803abc810f`. iPFlakies records 12 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
24 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is BSD-3-Clause. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=198424133584acc18cb41c8d18d91f803abc810f
mkdir -p workspaces && cd workspaces
curl -fsSL -o odinweb.tar.gz "https://codeload.github.com/python-odin/odinweb/tar.gz/$rev"
mkdir odinweb && tar -xzf odinweb.tar.gz -C odinweb --strip-components=1
cd odinweb && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect dcc9a952803a07aeafe7cb488bc42bafd1a76a9b1113f1f8761d6669be55e9fd
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:odinweb-1984241 recipes/odinweb
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version in the project's Travis matrix.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `odin`, and `pytest-mock`, whose fixture the tests use. `pytest-cov` and `mock` are never
  imported, so they are not installed.
- **Collection** is limited to `tests`, as in Travis.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
