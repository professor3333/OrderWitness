# Recipe: pyMeterBus at bc853aa

A reviewed, reproducible guest environment for `ganehag/pyMeterBus` at revision `bc853aa38ac6b10301bdf97f13ac25b36985316f`. iPFlakies records
one victim with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 27 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is BSD-3-Clause licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=bc853aa38ac6b10301bdf97f13ac25b36985316f
mkdir -p workspaces && cd workspaces
curl -fsSL -o pyMeterBus.tar.gz "https://codeload.github.com/ganehag/pyMeterBus/tar.gz/$rev"
mkdir pyMeterBus && tar -xzf pyMeterBus.tar.gz -C pyMeterBus --strip-components=1
cd pyMeterBus && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 898b46b20ec29e8236d3a1486d40bfec5a6b0374343a7c691c61a731a53c5a71
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pyMeterBus-bc853aa recipes/pyMeterBus
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis tests 2.7 and 3.5 to 3.7).
- **pytest 7.0.1**: the project does not pin pytest.
- **Requirements**: the pins in `requirements.txt` (`enum34` and `future` apply only to Python 2). `codecov` and `pytest-cov` are not installed.
- **linux/amd64**: `pycryptodome` 3.7.3 has no arm64 wheel, and the slim image has no compiler.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
