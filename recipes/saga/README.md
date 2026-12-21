# Recipe: saga at 7beaae8

A reviewed, reproducible guest environment for `saga-vcs/saga` at revision
`7beaae8831696ce813aa85620387e416719198db`. iPFlakies records 12 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
142 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is not declared: the repository has no license file, and its `setup.py` names none, so the recipe records `NONE`, the SPDX term for a project that declares none. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=7beaae8831696ce813aa85620387e416719198db
mkdir -p workspaces && cd workspaces
curl -fsSL -o saga.tar.gz "https://codeload.github.com/saga-vcs/saga/tar.gz/$rev"
mkdir saga && tar -xzf saga.tar.gz -C saga --strip-components=1
cd saga && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect fb49153709873ba4a0e60ef64ba7fe9b04137fbd1ac2375e469f2fdfc0dabc1b
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:saga-7beaae8 recipes/saga
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the only version its GitHub test workflow uses; `python_requires >=3.6` and the classifier name no newer one.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `requirements.txt` and the install requirements: beautifulsoup4 (also named as `bs4`), XlsxWriter, html5lib and requests.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
