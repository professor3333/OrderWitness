# Recipe: fastapi-sqlalchemy at 8ddf0ed

A reviewed, reproducible guest environment for `mfreeborn/fastapi-sqlalchemy` at revision
`8ddf0edab22873365441757107ce21234bc09f8f`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
54 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=8ddf0edab22873365441757107ce21234bc09f8f
mkdir -p workspaces && cd workspaces
curl -fsSL -o fastapi-sqlalchemy.tar.gz "https://codeload.github.com/mfreeborn/fastapi-sqlalchemy/tar.gz/$rev"
mkdir fastapi-sqlalchemy && tar -xzf fastapi-sqlalchemy.tar.gz -C fastapi-sqlalchemy --strip-components=1
cd fastapi-sqlalchemy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 8033c40f65b5bde5ef21d55fec40a07edfd40e7395094123da0f21d951c9790d
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:fastapi-sqlalchemy-8ddf0ed recipes/fastapi-sqlalchemy
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares.
- **pytest 5.2.2, and the other pins of the frozen `requirements.txt`** for what the code and the tests use. The
  linters, the coverage tools and PyYAML are not installed.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
