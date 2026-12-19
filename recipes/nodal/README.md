# Recipe: nodal at 261eeef

A reviewed, reproducible guest environment for `thimic/nodal` at revision
`261eeefd50298765c5722c5f7da72e6f2927bd3e`. iPFlakies records 3 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
117 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=261eeefd50298765c5722c5f7da72e6f2927bd3e
mkdir -p workspaces && cd workspaces
curl -fsSL -o nodal.tar.gz "https://codeload.github.com/thimic/nodal/tar.gz/$rev"
mkdir nodal && tar -xzf nodal.tar.gz -C nodal --strip-components=1
cd nodal && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 5067b39b3081c8fe6057d8f0c8d9e9d7a309889d03dddf55d4f94ef76e489c93
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:nodal-261eeef recipes/nodal
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the only version the project declares (its GitHub workflow and `python_requires`).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `pyyaml ~=5.1`, the only install requirement. `flake8` only lints, so it is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
