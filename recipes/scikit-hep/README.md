# Recipe: scikit-hep at e78234d

A reviewed, reproducible guest environment for `scikit-hep/scikit-hep` at revision
`e78234da9e754e380a7d871afb56b20baa73b99b`. iPFlakies records one order-dependent pair at this revision
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was position 1 of the
pre-registered screening sample, where it was recorded as *victim fails alone*: the victim writes a file into its
working directory, which was the read-only source mount. With a scratch copy of the source
([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)) the pair reproduces.

The project is BSD-3-Clause licensed. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=e78234da9e754e380a7d871afb56b20baa73b99b
mkdir -p workspaces && cd workspaces
curl -fsSL -o scikit-hep.tar.gz "https://codeload.github.com/scikit-hep/scikit-hep/tar.gz/$rev"
mkdir scikit-hep && tar -xzf scikit-hep.tar.gz -C scikit-hep --strip-components=1
cd scikit-hep && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 72e713fe618d057ccc5b02bfe18ba08db9a46dd7c9ec801326593be497663c0d
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:scikit-hep-e78234d recipes/scikit-hep
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (its CI tests 2.7, 3.6 and 3.8).
- **pytest 7.0.1**: the project asks only for `pytest>3.0`.
- **Requirements**: `requirements.txt`, which `setup.py` reads as its install requirements, resolved with
  `uv pip compile --exclude-newer 2022-02-20`.
- **linux/amd64**: `boost-histogram` 0.6.2 and `iminuit` 1.3.10 have no arm64 wheels, and the slim image has no
  compiler.
- **Scratch-copy workspace**: the victim saves `npds.npz` into its working directory, so it needs a writable copy of
  the source. The incident records the workspace.
