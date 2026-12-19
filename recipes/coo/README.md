# Recipe: coo at da9e75d

A reviewed, reproducible guest environment for `wilfredinni/coo` at revision
`da9e75d46ed65599cd2223b029ac30c08496a80b`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
2 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=da9e75d46ed65599cd2223b029ac30c08496a80b
mkdir -p workspaces && cd workspaces
curl -fsSL -o coo.tar.gz "https://codeload.github.com/wilfredinni/coo/tar.gz/$rev"
mkdir coo && tar -xzf coo.tar.gz -C coo --strip-components=1
cd coo && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 9229534afbb7d9296574c0f436c9f0d84c13a9bcced2e9018b3ba4aa89924a65
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:coo-da9e75d recipes/coo
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (the classifiers and `pyproject.toml`).
- **pytest 4.6.11**: the newest release within the project's `^4.0` constraint.
- **Requirements**: the declared dependencies `pendulum` and `python-twitter`.
- **No network**: guests are offline, so a test that calls Twitter fails there.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
