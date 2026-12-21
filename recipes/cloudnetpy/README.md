# Recipe: cloudnetpy at 26f2607

A reviewed, reproducible guest environment for `tukiains/cloudnetpy` at revision
`26f2607b890630146469cfa410fce99438ceee3f`. iPFlakies records 20 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
150 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=26f2607b890630146469cfa410fce99438ceee3f
mkdir -p workspaces && cd workspaces
curl -fsSL -o cloudnetpy.tar.gz "https://codeload.github.com/tukiains/cloudnetpy/tar.gz/$rev"
mkdir cloudnetpy && tar -xzf cloudnetpy.tar.gz -C cloudnetpy --strip-components=1
cd cloudnetpy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 002004042664b2ef02a70b791ca02741af2627a2464e970c9242e19cf8e95fe4
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:cloudnetpy-26f2607 recipes/cloudnetpy
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the only version the project declares (Travis, and its only classifier).
- **pytest 7.0.1**: the project pins none; Travis installs it unpinned.
- **Requirements**: the install requirements in `setup.py`: numpy, scipy, netCDF4, matplotlib and requests. `requirements.txt` holds only `.`, the package itself, which runs from the source tree instead. Travis installs `pytest-cov` and `pylint` only to report coverage and lint, so they are not installed.
- **Collection is limited to `tests/unit`**, as Travis runs `pytest tests/unit/`.
- **linux/amd64**: the arm64 build failed: matplotlib 3.3.4 has no arm64 wheel for Python 3.6, and its source build failed while configuring the FreeType it bundles. The protocol's one amd64 retry built it, so the image runs under emulation on arm64 hardware.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
