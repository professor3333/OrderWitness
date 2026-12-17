# Recipe: plai at 1d3bfb0

A reviewed, reproducible guest environment for `matheusbsilva/plai` at revision `1d3bfb0438bb6bd2f8d8e42f17207f9449319763`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 106 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is not declared: the repository has no license file and no package metadata at this revision, so the recipe records `NONE`, the SPDX term for a project that declares none. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=1d3bfb0438bb6bd2f8d8e42f17207f9449319763
mkdir -p workspaces && cd workspaces
curl -fsSL -o plai.tar.gz "https://codeload.github.com/matheusbsilva/plai/tar.gz/$rev"
mkdir plai && tar -xzf plai.tar.gz -C plai --strip-components=1
cd plai && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect d01ef8f477302b3f5a0e9185c03904fb7c4f6ba86ccd8f72a8c9a674bb8ad673
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:plai-1d3bfb0 recipes/plai
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (its GitHub workflow).
- **pytest 5.3.0, and the other pins of `requirements.txt`**: the project's `requirements.txt` is a freeze, which counts as a lock, so its pins are used for what the code and tests use: `lark-parser` 0.7.7, `pandas` 0.25.3, `python-dateutil` 2.8.1, `six` 1.13.0, and pytest with `attrs` 19.3.0, `more-itertools` 7.2.0, `packaging` 19.2, `pluggy` 0.13.1, `py` 1.8.0, `pyparsing` 2.4.5 and `wcwidth` 0.1.7. `numpy` and `pytz`, which the freeze omits, are resolved at the cutoff. The freeze's Jupyter, IPython, notebook and `flake8` packages are tools the tests never import, so they are not installed.
- **linux/amd64**: `pandas` 0.25.3 has no arm64 wheel and needs a compiler, which the guest does not have, so the protocol's one amd64 retry built the image.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
