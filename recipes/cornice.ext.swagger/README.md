# Recipe: cornice.ext.swagger at 17a63e8

A reviewed, reproducible guest environment for `Cornices/cornice.ext.swagger` at revision
`17a63e86751c7d8f1b2b75d49056161c80f4cef2`. iPFlakies records one victim with several polluters at this revision
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position 8 of
the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is Apache-2.0 licensed. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=17a63e86751c7d8f1b2b75d49056161c80f4cef2
mkdir -p workspaces && cd workspaces
curl -fsSL -o cornice.ext.swagger.tar.gz "https://codeload.github.com/Cornices/cornice.ext.swagger/tar.gz/$rev"
mkdir cornice.ext.swagger && tar -xzf cornice.ext.swagger.tar.gz -C cornice.ext.swagger --strip-components=1
cd cornice.ext.swagger && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 81f5a6945916a87fe96da22215b8c46cc23773de9f2e7f3743512bef404e0af0
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:cornice.ext.swagger-17a63e8 recipes/cornice.ext.swagger
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers, tox and Travis list 3.5 to 3.8).
- **pytest 7.0.1**: the project does not pin pytest, so the release current at the dataset's publication.
- **Requirements**: the project's pinned `requirements.txt` (pyramid 1.10.4, cornice 5.0.2 and their pins), plus the
  three development packages the tests import (`flex`, `WebTest`, `mock`), resolved with
  `uv pip compile --exclude-newer 2022-02-20`.
- Development tooling from `dev-requirements.txt` that the tests never import (coverage, coveralls, flake8, tox,
  pytest-cov and others) is not installed. Coverage options appear only on tox's command line, not in pytest's
  configuration, so collection does not need `pytest-cov`.
