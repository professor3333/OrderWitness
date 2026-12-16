# Recipe: devtracker at ea892d6

A reviewed, reproducible guest environment for `ConSou/devtracker` at revision `ea892d6d48aa5d4627b429469b59ae3f0ce7f10f`. iPFlakies records
victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 84 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=ea892d6d48aa5d4627b429469b59ae3f0ce7f10f
mkdir -p workspaces && cd workspaces
curl -fsSL -o devtracker.tar.gz "https://codeload.github.com/ConSou/devtracker/tar.gz/$rev"
mkdir devtracker && tar -xzf devtracker.tar.gz -C devtracker --strip-components=1
cd devtracker && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect a1de6db0339dac357a631efdbd065b993ec1864cccd78c160f7f340771982a84
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:devtracker-ea892d6 recipes/devtracker
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis's `3.7-dev`).
- **pytest 3.5.1**: the pin in `requirements.txt`.
- **Requirements**: none beyond pytest; the project has no install requirements. `requirements.txt` also pins `setuptools==39.1.0`, which only `setup.py` imports, so that pin is left out; the lock still holds the `setuptools` that pytest 3.5.1 depends on, resolved at the cutoff.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
