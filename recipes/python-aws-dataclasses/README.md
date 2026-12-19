# Recipe: python-aws-dataclasses at 30bfe90

A reviewed, reproducible guest environment for `hypoport/python-aws-dataclasses` at revision
`30bfe90457a83957d10ec18fe7d61439b5b74280`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
7 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=30bfe90457a83957d10ec18fe7d61439b5b74280
mkdir -p workspaces && cd workspaces
curl -fsSL -o python-aws-dataclasses.tar.gz "https://codeload.github.com/hypoport/python-aws-dataclasses/tar.gz/$rev"
mkdir python-aws-dataclasses && tar -xzf python-aws-dataclasses.tar.gz -C python-aws-dataclasses --strip-components=1
cd python-aws-dataclasses && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect cbd022eeeb900f71635650522a7ad26d7420bb4b3f06033b915bfa9fa2c31e8f
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:python-aws-dataclasses-30bfe90 recipes/python-aws-dataclasses
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version in the classifiers. The Pipfile names 3.6.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `arrow`, the only install requirement on Python 3.7 (`dataclasses` is for 3.6 only).
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
