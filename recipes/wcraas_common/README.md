# Recipe: wcraas_common at af209ab

A reviewed, reproducible guest environment for `WCraaS/wcraas_common` at revision
`af209ab412c18473edfaaf2871eef9c0357b91e9`. iPFlakies records one order-dependent pair at this revision
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position 4 of
the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests and a
dependency lock only.

## Fetch and verify the source

```bash
rev=af209ab412c18473edfaaf2871eef9c0357b91e9
mkdir -p workspaces && cd workspaces
curl -fsSL -o wcraas_common.tar.gz "https://codeload.github.com/WCraaS/wcraas_common/tar.gz/$rev"
mkdir wcraas_common && tar -xzf wcraas_common.tar.gz -C wcraas_common --strip-components=1
cd wcraas_common && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect a9f79298e2a6407bf2ba99a8c07b7008f081af347cfd1f80044d0e4c91550a84
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:wcraas_common-af209ab recipes/wcraas_common
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (classifiers, tox and Travis list 3.6 and 3.7).
- **pytest 4.6.5**: the project's own pin in `requirements_dev.txt`.
- **Install requirements** from `setup.py` (`aio-pika`, `environs`, `yarl>=1.3.0`), resolved with
  `uv pip compile --exclude-newer 2022-02-20`, the dataset's publication date. `atomicwrites` resolves to 1.4.1:
  its earlier releases were deleted from PyPI in July 2022.
- Development tooling from `requirements_dev.txt` that the tests never import (bump2version, watchdog, flake8, tox,
  coverage, Sphinx, twine, pytest-runner) is not installed.
- No network is needed: the tests read configuration from environment variables and never connect to a broker.
