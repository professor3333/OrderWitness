# Recipe: fissa at 2077a8c

A reviewed, reproducible guest environment for `rochefort-lab/fissa` at revision `2077a8c8a029948dcf1d4c352f785700f42aff9f`. iPFlakies records
one victim with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 45 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is GPL-3.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=2077a8c8a029948dcf1d4c352f785700f42aff9f
mkdir -p workspaces && cd workspaces
curl -fsSL -o fissa.tar.gz "https://codeload.github.com/rochefort-lab/fissa/tar.gz/$rev"
mkdir fissa && tar -xzf fissa.tar.gz -C fissa --strip-components=1
cd fissa && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 1448cce46634aee65b81801a0b5dd3b7654904fac3c2fabf801ccd3fe549d99a
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:fissa-2077a8c recipes/fissa
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and Travis go to 3.8).
- **pytest 7.0.1**: `requirements-dev.txt` asks for `pytest>=3.5.0`, which is not a pin.
- **Requirements**: `requirements.txt` (numpy, scipy, scikit-learn, scikit-image, shapely, tifffile, Pillow, read-roi and future), plus `imageio` from `requirements-dev.txt`, which a test imports. Lint, notebook, plotting and documentation tools are not installed.
- **linux/amd64**: on arm64, `shapely` 1.8.1.post1 has no wheel, and its source build installs without the GEOS library it loads at run time.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
