# Recipe: schematics_to_swagger at d9c1c9e

A reviewed, reproducible guest environment for `Alexei-Kornienko/schematics_to_swagger` at revision
`d9c1c9e43a25c5a4ff60701b3bf22fc039c815c2`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
125 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=d9c1c9e43a25c5a4ff60701b3bf22fc039c815c2
mkdir -p workspaces && cd workspaces
curl -fsSL -o schematics_to_swagger.tar.gz "https://codeload.github.com/Alexei-Kornienko/schematics_to_swagger/tar.gz/$rev"
mkdir schematics_to_swagger && tar -xzf schematics_to_swagger.tar.gz -C schematics_to_swagger --strip-components=1
cd schematics_to_swagger && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 19b521d699ccb17063f670c5f45a9812ff2a03efd102b199c1c41ac8d9bda3cd
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:schematics_to_swagger-d9c1c9e recipes/schematics_to_swagger
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (the classifiers and Travis).
- **pytest 7.0.1**: the project only asks for 3.6 or later.
- **Requirements**: `schematics`, the only install requirement. `pytest-cov` and `codecov` report coverage, `flake8` lints and `pytest-runner` only runs pytest from `setup.py`, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
