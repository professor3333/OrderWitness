# Recipe: metcli at 4658176

A reviewed, reproducible guest environment for `ozzywalsh/metcli` at revision `4658176034cea68955849bf488494c8ce3ffcbcd`. iPFlakies records
two victims with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 30 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=4658176034cea68955849bf488494c8ce3ffcbcd
mkdir -p workspaces && cd workspaces
curl -fsSL -o metcli.tar.gz "https://codeload.github.com/ozzywalsh/metcli/tar.gz/$rev"
mkdir metcli && tar -xzf metcli.tar.gz -C metcli --strip-components=1
cd metcli && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect f90907a1c0e3e995d10f1fcfd21d7265a7496b91d4996869079e98b260dadf03
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:metcli-4658176 recipes/metcli
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the only version the classifiers declare (CircleCI uses 3.7).
- **pytest 4.1.1**: the project's pin in `requirements.txt`, a full freeze.
- **Requirements**: the freeze's pins for what the code and tests use: `requests` and its dependencies, `termcolor`, `requests-mock` and pytest with its dependencies. `atomicwrites` 1.2.1 was deleted from PyPI, so it resolves under the protocol's `atomicwrites` exception. `twine` and its packaging tools are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
