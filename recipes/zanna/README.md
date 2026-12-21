# Recipe: zanna at 4c28b5e

A reviewed, reproducible guest environment for `MirkoRossini/zanna` at revision
`4c28b5ea3940fba69bee3fdf965a039c9b8f45c5`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
153 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is BSD-3-Clause. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=4c28b5ea3940fba69bee3fdf965a039c9b8f45c5
mkdir -p workspaces && cd workspaces
curl -fsSL -o zanna.tar.gz "https://codeload.github.com/MirkoRossini/zanna/tar.gz/$rev"
mkdir zanna && tar -xzf zanna.tar.gz -C zanna --strip-components=1
cd zanna && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 009d744a4fa9b1195470e36d03b5e9ff88f183ce95f2e837bf8dd8e5b173d8e1
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:zanna-4c28b5e recipes/zanna
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (Travis's `3.6-dev`, a pre-release of 3.6, and tox's `py36`; the classifiers stop at 3.5).
- **pytest 7.0.1**: the project pins none.
- **No other requirements**: `requirements.txt` is empty. `requirements_build.txt` names nose, invoke, flake8, pytest-cov, Sphinx, tox and tox-travis, which run, lint, document or report, and nothing imports them, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
