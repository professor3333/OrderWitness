# Recipe: PyJsonFriendly at 8b1ee49

A reviewed, reproducible guest environment for `maboualidev/PyJsonFriendly` at revision `8b1ee498bc7a27024851b5101bf09913031e2477`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 67 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=8b1ee498bc7a27024851b5101bf09913031e2477
mkdir -p workspaces && cd workspaces
curl -fsSL -o PyJsonFriendly.tar.gz "https://codeload.github.com/maboualidev/PyJsonFriendly/tar.gz/$rev"
mkdir PyJsonFriendly && tar -xzf PyJsonFriendly.tar.gz -C PyJsonFriendly --strip-components=1
cd PyJsonFriendly && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 463c6ff74b72af8ad1941992a01e9e2cc076fdb9c824c50b7e0c6a4e84b056a8
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:PyJsonFriendly-8b1ee49 recipes/PyJsonFriendly
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the one version the project names (`python_requires >=3.7`, and `python=3.7` in `environment.yml`).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `numpy`.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
