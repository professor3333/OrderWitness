# Recipe: SCout at 8fd1eca

A reviewed, reproducible guest environment for `holzkohlengrill/SCout` at revision
`8fd1eca0607b27d6e0c537b2ea1211d23356edff`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
82 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=8fd1eca0607b27d6e0c537b2ea1211d23356edff
mkdir -p workspaces && cd workspaces
curl -fsSL -o SCout.tar.gz "https://codeload.github.com/holzkohlengrill/SCout/tar.gz/$rev"
mkdir SCout && tar -xzf SCout.tar.gz -C SCout --strip-components=1
cd SCout && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect d0394f92591bc1846ceb5f3c6cd96fde0435790f1b3127e1a4d962d893ee6605
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:SCout-8fd1eca recipes/SCout
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the only version in the project's Travis file (`3.7-dev`; [ADR
  0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **pytest 7.0.1**: the project pins none.
- **No requirements**: the package declares none, and the tests import only it and the standard library.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
