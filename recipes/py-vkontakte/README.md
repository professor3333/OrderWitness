# Recipe: py-vkontakte at b03246b

A reviewed, reproducible guest environment for `sgaynetdinov/py-vkontakte` at revision `b03246b8d4b6f5ee5ab7e5c67e09e1f14b85fd9c`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 100 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=b03246b8d4b6f5ee5ab7e5c67e09e1f14b85fd9c
mkdir -p workspaces && cd workspaces
curl -fsSL -o py-vkontakte.tar.gz "https://codeload.github.com/sgaynetdinov/py-vkontakte/tar.gz/$rev"
mkdir py-vkontakte && tar -xzf py-vkontakte.tar.gz -C py-vkontakte --strip-components=1
cd py-vkontakte && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect fcf8c50c498e4b741e2906a5a561dc39885515820377a245415c4c0ec107bc4f
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:py-vkontakte-b03246b recipes/py-vkontakte
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (the classifiers and its GitHub workflow).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `pytest-mock` from `requirements-dev.txt`, whose `mocker` fixture the tests use. The project has no install requirements. The rest of `requirements-dev.txt` (`isort`, `pylint`) serves linting, and the tests never import it, so it is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
