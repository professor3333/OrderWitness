# Recipe: colltools at e50f98c

A reviewed, reproducible guest environment for `JakubTesarek/colltools` at revision `e50f98ccda33ab409fcdba277a39f071824e24c7`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 92 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=e50f98ccda33ab409fcdba277a39f071824e24c7
mkdir -p workspaces && cd workspaces
curl -fsSL -o colltools.tar.gz "https://codeload.github.com/JakubTesarek/colltools/tar.gz/$rev"
mkdir colltools && tar -xzf colltools.tar.gz -C colltools --strip-components=1
cd colltools && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 15109170cbef0cb746c830d85fa7d6853b5ba8cbe4a215af71473d641e7b7468
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:colltools-e50f98c recipes/colltools
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis and the classifiers).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: none beyond pytest; the project has no install requirements. The rest of its `test` extra (`pytest-cov`, `codecov`, `mypy`, `pylint`, `sphinx`, `sphinxcontrib-spelling`) serves coverage, linting and documentation, and the tests never import it, so it is not installed. Travis also installs the `python-enchant` system package for the spelling check; the guest has none.
- **Collection**: limited to `tests`, the directory the project's `make test` runs (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
