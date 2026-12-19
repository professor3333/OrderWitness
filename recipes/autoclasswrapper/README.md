# Recipe: autoclasswrapper at af43dd8

A reviewed, reproducible guest environment for `pierrepo/autoclasswrapper` at revision
`af43dd833e5586386098d1793a59332e968069da`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
64 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is BSD-3-Clause. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=af43dd833e5586386098d1793a59332e968069da
mkdir -p workspaces && cd workspaces
curl -fsSL -o autoclasswrapper.tar.gz "https://codeload.github.com/pierrepo/autoclasswrapper/tar.gz/$rev"
mkdir autoclasswrapper && tar -xzf autoclasswrapper.tar.gz -C autoclasswrapper --strip-components=1
cd autoclasswrapper && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 97d8684c016a878a907a081c8864e4afb97c7ecf875dd2b2c61f233d2c4ee0db
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:autoclasswrapper-af43dd8 recipes/autoclasswrapper
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version in the project's Travis matrix. Its classifiers name up to 3.6.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the install requirements `numpy`, `pandas`, `scipy`, `matplotlib` and `chardet`.
- **Collection** is limited to `tests`, as in `make test`.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
