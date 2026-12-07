# Recipe: vcdriver at 2f311df

A reviewed, reproducible guest environment for `Osirium/vcdriver` at revision `2f311df9a73c82b5837d01bac16a10eb4db955eb`. iPFlakies records
one victim with several polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 13 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=2f311df9a73c82b5837d01bac16a10eb4db955eb
mkdir -p workspaces && cd workspaces
curl -fsSL -o vcdriver.tar.gz "https://codeload.github.com/Osirium/vcdriver/tar.gz/$rev"
mkdir vcdriver && tar -xzf vcdriver.tar.gz -C vcdriver --strip-components=1
cd vcdriver && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 033c017928284c98ca1b6df622d390b6421b198f6844a4fa65a634d3b12ace0a
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:vcdriver-2f311df recipes/vcdriver
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis tests 2.7 and 3.4 to 3.7).
- **pytest 7.0.1**: `test_requirements.txt` does not pin pytest.
- **Requirements**: the pinned `requirements.txt` and `mock` from `test_requirements.txt`. The Python 2 backports `enum34`, `ipaddress` and `ordereddict` are left out: neither the tests nor vcdriver import them, and `enum34` breaks the standard library's `enum` on Python 3. `pytest-cov` is not installed.
- **linux/amd64**: `cffi` 1.11.5 has no arm64 wheel, and the slim image has no compiler.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
