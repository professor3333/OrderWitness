# Recipe: pyradigm at 01d47cf

A reviewed, reproducible guest environment for `raamana/pyradigm` at revision
`01d47cf34a9af4bb104e2891559059a522221b4d`. iPFlakies records 14 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
145 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=01d47cf34a9af4bb104e2891559059a522221b4d
mkdir -p workspaces && cd workspaces
curl -fsSL -o pyradigm.tar.gz "https://codeload.github.com/raamana/pyradigm/tar.gz/$rev"
mkdir pyradigm && tar -xzf pyradigm.tar.gz -C pyradigm --strip-components=1
cd pyradigm && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 34a6a20600467edc59face980f07e9c57aa2dd6a50dc7c0257952fe53100cc18
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pyradigm-01d47cf recipes/pyradigm
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (the classifiers and Travis).
- **pytest 7.0.1**: `requirements_dev.txt` asks only for 5.0.1 or later.
- **Requirements**: `numpy` and `scipy` from `requirements.txt`, and `setuptools`, an install requirement. `scikit-learn`, which one helper in `pyradigm/tests/test_MultiDataset.py` imports, is declared nowhere, so it is not installed ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
