# Recipe: compilertools at 7b898cb

A reviewed, reproducible guest environment for `JGoutin/compilertools` at revision `7b898cb6970f5f25c5356b15a2efd0cb2e54d566`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 73 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is BSD-2-Clause. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=7b898cb6970f5f25c5356b15a2efd0cb2e54d566
mkdir -p workspaces && cd workspaces
curl -fsSL -o compilertools.tar.gz "https://codeload.github.com/JGoutin/compilertools/tar.gz/$rev"
mkdir compilertools && tar -xzf compilertools.tar.gz -C compilertools --strip-components=1
cd compilertools && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 5a6afa3e45b3538123f130861f55dd1fc9aff7b383cdb43669fd10f2aa215604
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:compilertools-7b898cb recipes/compilertools
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and Travis go to 3.8).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `numpy` and `Cython`, which Travis installs and the tests import. `x86cpu` is not installed: the tests skip without it, and it publishes no Linux wheel, so its build needs a compiler. `pytest-cov`, `coverage` and `codecov` are not installed either.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
