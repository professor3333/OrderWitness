# Recipe: pytm at 724df0c

A reviewed, reproducible guest environment for `izar/pytm` at revision
`724df0c6346706e9c3678bee11e23d9609d8fa4c`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
136 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=724df0c6346706e9c3678bee11e23d9609d8fa4c
mkdir -p workspaces && cd workspaces
curl -fsSL -o pytm.tar.gz "https://codeload.github.com/izar/pytm/tar.gz/$rev"
mkdir pytm && tar -xzf pytm.tar.gz -C pytm --strip-components=1
cd pytm && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect a24320e53d0c4fd38227703f891dcf2d85aa99257d0c728ca64ede205924cb70
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pytm-724df0c recipes/pytm
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: `python_requires >=3` names no minor version, and the project's Dockerfile builds on `python:3.8.2`. Both readings give 3.8 ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **pytest 7.0.1**: the project pins none.
- **No other requirements**: the package declares none, and its tests import nothing outside the standard library and the package.
- **Collection is limited to `tests`**, where the project's GitHub workflow runs its tests.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
