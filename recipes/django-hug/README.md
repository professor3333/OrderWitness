# Recipe: django-hug at 778b16f

A reviewed, reproducible guest environment for `jounderwood/django-hug` at revision `778b16f568ce9fdb01f360b7bff89c9d8b6c2ef7`. iPFlakies records
two victims with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 17 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=778b16f568ce9fdb01f360b7bff89c9d8b6c2ef7
mkdir -p workspaces && cd workspaces
curl -fsSL -o django-hug.tar.gz "https://codeload.github.com/jounderwood/django-hug/tar.gz/$rev"
mkdir django-hug && tar -xzf django-hug.tar.gz -C django-hug --strip-components=1
cd django-hug && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 1964bbbdc3c9a668ce7bb288a9db83af2a461d488dc9aa6d542fe675ebd3401a
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:django-hug-778b16f recipes/django-hug
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the classifiers declare (3.6 and 3.7).
- **pytest 7.0.1**: `requirements-dev.txt` does not pin pytest.
- **Requirements**: `requirements.txt` (Django, pydantic, wrapt), plus `pytest-django` from `requirements-dev.txt`, whose `client` fixture the tests use. Formatters, type checkers, coverage, `pytest-env` (no variables configured) and `pytest-mypy` are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
