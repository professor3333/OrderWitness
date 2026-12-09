# Recipe: tokendito at f5d8e51

A reviewed, reproducible guest environment for `dowjones/tokendito` at revision `f5d8e5171ddcca0c62925263ddb80535f51aded3`. iPFlakies records
two victims, each with three polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 47 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is Apache-2.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=f5d8e5171ddcca0c62925263ddb80535f51aded3
mkdir -p workspaces && cd workspaces
curl -fsSL -o tokendito.tar.gz "https://codeload.github.com/dowjones/tokendito/tar.gz/$rev"
mkdir tokendito && tar -xzf tokendito.tar.gz -C tokendito --strip-components=1
cd tokendito && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 0990157aa26c577584b6b2a9d2477da2f7fd71e3fb90575888792aa2f46635a7
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:tokendito-f5d8e51 recipes/tokendito
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and its CI go to 3.8).
- **pytest 7.0.1**: `requirements-dev.txt` does not pin pytest.
- **Requirements**: `requirements.txt`, plus `pytest-mock` (the tests use `mocker`), `pytest-env` (`tox.ini` sets variables through it) and `semver` (a test imports it) from `requirements-dev.txt`. `pytest-ordering` is left out because it would reorder the controlled test order; lint tools and `pexpect` (functional tests only) are not installed.
- **Collection**: limited to `tests` (`ow-curate draft --path`), as tox runs it.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
