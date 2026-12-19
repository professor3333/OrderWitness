# Recipe: IOCynergy at 1821423

A reviewed, reproducible guest environment for `omersaraf/IOCynergy` at revision
`1821423680f741d8ca06bcc6a02c8b21156f9ba0`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
10 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=1821423680f741d8ca06bcc6a02c8b21156f9ba0
mkdir -p workspaces && cd workspaces
curl -fsSL -o IOCynergy.tar.gz "https://codeload.github.com/omersaraf/IOCynergy/tar.gz/$rev"
mkdir IOCynergy && tar -xzf IOCynergy.tar.gz -C IOCynergy --strip-components=1
cd IOCynergy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 57fccd63028db32322ea6f8a5adaa6174dc392ebc60d3a6e97df566b0c541629
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:IOCynergy-1821423 recipes/IOCynergy
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version in the classifiers, and the one the GitHub workflow uses.
- **pytest 7.0.1**: the project pins none.
- **No requirements**: the package declares none, and the tests import only pytest and the standard library.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
