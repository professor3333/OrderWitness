# Recipe: Tale at a2a2644

A reviewed, reproducible guest environment for `irmen/Tale` at revision
`a2a26443465ab6978b32d9253e833471500e7b68`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
118 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is LGPL-3.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=a2a26443465ab6978b32d9253e833471500e7b68
mkdir -p workspaces && cd workspaces
curl -fsSL -o Tale.tar.gz "https://codeload.github.com/irmen/Tale/tar.gz/$rev"
mkdir Tale && tar -xzf Tale.tar.gz -C Tale --strip-components=1
cd Tale && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 86e969ec023df46b44e9f6b8a46aa2c61b222fea76bcbf621cb861c8e63ec78e
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:Tale-a2a2644 recipes/Tale
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers, tox and Travis).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirements `appdirs`, `colorama`, `smartypants` and `serpent`. `pytest-runner`, a setup requirement, only runs pytest from `setup.py`, so it is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
