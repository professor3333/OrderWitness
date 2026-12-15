# Recipe: l293d at c026a9b

A reviewed, reproducible guest environment for `jamesevickery/l293d` at revision `c026a9b58769f23d3e999234ba9df30fb021f949`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 68 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=c026a9b58769f23d3e999234ba9df30fb021f949
mkdir -p workspaces && cd workspaces
curl -fsSL -o l293d.tar.gz "https://codeload.github.com/jamesevickery/l293d/tar.gz/$rev"
mkdir l293d && tar -xzf l293d.tar.gz -C l293d --strip-components=1
cd l293d && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 08a6ce9064fd4665d37b5fa88183e4f308bda5d14238d8c6d75339424e47fb51
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:l293d-c026a9b recipes/l293d
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (classifiers go to 3.7).
- **pytest 3.5.0**: the project's pin in its frozen `requirements.txt`, the same as `Pipfile.lock`'s.
- **Requirements**: the freeze's pins for what the tests use (attrs, more-itertools, pluggy, py, six). The Python 2 backports `configparser`, `enum34` and `funcsigs` and the linters `flake8`, `mccabe`, `pycodestyle` and `pyflakes` are not installed.
- **Collection**: limited to `tests`, as in Travis (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
