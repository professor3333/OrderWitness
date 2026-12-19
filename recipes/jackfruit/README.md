# Recipe: jackfruit at 350a41a

A reviewed, reproducible guest environment for `zzzzlzzzz/jackfruit` at revision
`350a41aa28e2bdc9367f9dd5e686b21125828589`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
111 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is LGPL-3.0, as its package metadata declares; its `LICENSE` file holds the text of the GPL-3.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=350a41aa28e2bdc9367f9dd5e686b21125828589
mkdir -p workspaces && cd workspaces
curl -fsSL -o jackfruit.tar.gz "https://codeload.github.com/zzzzlzzzz/jackfruit/tar.gz/$rev"
mkdir jackfruit && tar -xzf jackfruit.tar.gz -C jackfruit --strip-components=1
cd jackfruit && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 289ca8d8cd60d7adedded633d7896082ddc2448bfba553a4b789faacad703f8b
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:jackfruit-350a41a recipes/jackfruit
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (the classifiers).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `python-telegram-bot`, the only install requirement.
- **linux/amd64**: `backports.zoneinfo`, which `python-telegram-bot` needs on Python 3.7, has no arm64 wheel and needs a compiler, which the guest does not have, so the protocol's one amd64 retry built the image.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
