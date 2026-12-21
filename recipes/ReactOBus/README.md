# Recipe: ReactOBus at 841d5c0

A reviewed, reproducible guest environment for `ivoire/ReactOBus` at revision
`841d5c0442ffe92fcaec278e07053afe5b93d925`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
144 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is AGPL-3.0-or-later. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=841d5c0442ffe92fcaec278e07053afe5b93d925
mkdir -p workspaces && cd workspaces
curl -fsSL -o ReactOBus.tar.gz "https://codeload.github.com/ivoire/ReactOBus/tar.gz/$rev"
mkdir ReactOBus && tar -xzf ReactOBus.tar.gz -C ReactOBus --strip-components=1
cd ReactOBus && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 029d3f7f0b6aec97f0c3fed127a9eda373e15aec4ac684c2ecb8410a5240b14d
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:ReactOBus-841d5c0 recipes/ReactOBus
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (the classifiers; its Dockerfile's Debian 10 base also ships 3.7).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `requirements.txt`: PyYAML, pyzmq, SQLAlchemy and setproctitle. Travis installs `pytest-cov` and `coveralls` only to report coverage, so they are not installed.
- **Collection is limited to `tests`**, as Travis runs `py.test tests`.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
