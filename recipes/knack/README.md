# Recipe: knack at dc7b7d8

A reviewed, reproducible guest environment for `microsoft/knack` at revision `dc7b7d857ce3c11b2a3155b81f2470b3b579e7c9`. iPFlakies records
many victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 59 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=dc7b7d857ce3c11b2a3155b81f2470b3b579e7c9
mkdir -p workspaces && cd workspaces
curl -fsSL -o knack.tar.gz "https://codeload.github.com/microsoft/knack/tar.gz/$rev"
mkdir knack && tar -xzf knack.tar.gz -C knack --strip-components=1
cd knack && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 109d8e8627bfe40eee0e67b002787dcd076c3cee76f2ec3d83af8efc244ead0e
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:knack-dc7b7d8 recipes/knack
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers, tox and Travis go to 3.8).
- **pytest 5.3.5**: the project's pin in `requirements.txt`.
- **Requirements**: `requirements.txt`'s pins for the install requirements (argcomplete, colorama, jmespath, Pygments, PyYAML, six, tabulate), `mock`, and `vcrpy`, which `knack.testsdk` imports. `flake8` and `pylint` are not installed.
- **Collection**: limited to `tests` (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
