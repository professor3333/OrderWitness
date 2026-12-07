# Recipe: config-better at c14638d

A reviewed, reproducible guest environment for `kade-robertson/config-better` at revision `c14638da3fe95a669a04db2602e1f6ea15591c36`. iPFlakies records
several victims, each with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 15 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=c14638da3fe95a669a04db2602e1f6ea15591c36
mkdir -p workspaces && cd workspaces
curl -fsSL -o config-better.tar.gz "https://codeload.github.com/kade-robertson/config-better/tar.gz/$rev"
mkdir config-better && tar -xzf config-better.tar.gz -C config-better --strip-components=1
cd config-better && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 0dff75be20fe56f5db04e69a727afbcf6d8c8370b909100057c4e8390c1b0a65
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:config-better-c14638d recipes/config-better
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and GitHub Actions go to 3.8).
- **pytest 7.0.1**: the project does not pin pytest.
- **Requirements**: none; the tests use only the standard library. `pytest-cov`, `codecov` and `wheel` are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
