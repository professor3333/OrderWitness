# Recipe: filestack-python at 1bd6749

A reviewed, reproducible guest environment for `filestack/filestack-python` at revision
`1bd6749735e5c78dde767e0685ddfdf0cd7423e2`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
116 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=1bd6749735e5c78dde767e0685ddfdf0cd7423e2
mkdir -p workspaces && cd workspaces
curl -fsSL -o filestack-python.tar.gz "https://codeload.github.com/filestack/filestack-python/tar.gz/$rev"
mkdir filestack-python && tar -xzf filestack-python.tar.gz -C filestack-python --strip-components=1
cd filestack-python && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect eeb06648036fdbd8b17f9d7b2d91b1641cc624777fc08d8937b29965f7747441
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:filestack-python-1bd6749 recipes/filestack-python
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (Travis's `3.8-dev`, a pre-release of 3.8).
- **pytest 4.6.3, and the other pins of `requirements.txt`**: `httmock` 1.2.6, `requests` 2.22.0, `responses` 0.10.6 and `trafaret` 1.2.0. Travis installs this file, not `setup.py`, whose own pins differ (`requests` 2.23.0, `trafaret` 2.0.2). `coveralls` and `pytest-cov` only report coverage, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
