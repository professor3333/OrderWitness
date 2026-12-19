# Recipe: QTAF at c9141e8

A reviewed, reproducible guest environment for `Tencent/QTAF` at revision
`c9141e8fbdfd89f5f13dd59dfab17f9e8193dcf8`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
120 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is BSD-3-Clause, except for bundled third-party components, whose own terms its `LICENSE.TXT` lists. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=c9141e8fbdfd89f5f13dd59dfab17f9e8193dcf8
mkdir -p workspaces && cd workspaces
curl -fsSL -o QTAF.tar.gz "https://codeload.github.com/Tencent/QTAF/tar.gz/$rev"
mkdir QTAF && tar -xzf QTAF.tar.gz -C QTAF --strip-components=1
cd QTAF && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 428f490774740144a230bd045c95bf10e0bebce080370355248edf244dd3e3af
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:QTAF-c9141e8 recipes/QTAF
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (Travis). Its only Python classifier names 2.7.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `six` and `ply`, the whole of `requirements.txt`, and `setuptools`, whose `pkg_resources` the package imports.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
