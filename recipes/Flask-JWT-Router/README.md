# Recipe: Flask-JWT-Router at 0fb1e25

A reviewed, reproducible guest environment for `joegasewicz/Flask-JWT-Router` at revision
`0fb1e256c81409be6f08d8be12f07e5f58b4f914`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
140 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is GPL-3.0-or-later. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=0fb1e256c81409be6f08d8be12f07e5f58b4f914
mkdir -p workspaces && cd workspaces
curl -fsSL -o Flask-JWT-Router.tar.gz "https://codeload.github.com/joegasewicz/Flask-JWT-Router/tar.gz/$rev"
mkdir Flask-JWT-Router && tar -xzf Flask-JWT-Router.tar.gz -C Flask-JWT-Router --strip-components=1
cd Flask-JWT-Router && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect bb92cbe4635464a4cccdd277563b749ad5a9b65a669f6c3458a8853d3cb2ded2
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:Flask-JWT-Router-0fb1e25 recipes/Flask-JWT-Router
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers, and Travis's `3.8-dev`; the `Pipfile` asks for 3.7).
- **pytest 5.3.1, with the versions `Pipfile.lock` pins.** The project also commits a frozen `requirements.txt`, which pins pytest 5.2.2. When the two disagree, the `Pipfile.lock` is used, as at position 123 ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **Requirements**: the `Pipfile.lock` pins of what the package and its tests import: Flask, Flask-SQLAlchemy, PyJWT, python-dateutil, SQLAlchemy and Werkzeug, with Flask's own dependencies. `pipenv`, `pylint`, `twine`, Sphinx, `codecov`, `coverage` and `pytest-cov` manage, lint, document, release or report, and nothing imports them, so they are not installed. The `Pipfile` also lists the project itself, which runs from the source tree instead.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
