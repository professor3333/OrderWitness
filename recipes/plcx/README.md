# Recipe: plcx at 2756c0b

A reviewed, reproducible guest environment for `Cognexa/plcx` at revision
`2756c0ba78c4c9e572d95ba002708957bc55d4fa`. iPFlakies records 7 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
123 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=2756c0ba78c4c9e572d95ba002708957bc55d4fa
mkdir -p workspaces && cd workspaces
curl -fsSL -o plcx.tar.gz "https://codeload.github.com/Cognexa/plcx/tar.gz/$rev"
mkdir plcx && tar -xzf plcx.tar.gz -C plcx --strip-components=1
cd plcx && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 9cc054c6ef7e9d9f2283441dfc651de82578000866e3f1879719f266af0a774d
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:plcx-2756c0b recipes/plcx
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the only version the project declares (the classifiers, its `Pipfile` and its GitHub workflow).
- **pytest 5.3.2, and every other pin of `Pipfile.lock`'s default section**. The frozen `requirements.txt` pins other versions, and the `Pipfile.lock` is used when the two disagree ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- `black` and `isort`, the development section, only format code, and `pytest-runner` only runs pytest from `setup.py`, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
