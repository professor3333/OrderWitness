# Recipe: epsagon-python at b985d84

A reviewed, reproducible guest environment for `epsagon/epsagon-python` at revision `b985d8412848f9a0c98e2f15ae0967a6dba3517f`. iPFlakies records
three victims with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 23 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=b985d8412848f9a0c98e2f15ae0967a6dba3517f
mkdir -p workspaces && cd workspaces
curl -fsSL -o epsagon-python.tar.gz "https://codeload.github.com/epsagon/epsagon-python/tar.gz/$rev"
mkdir epsagon-python && tar -xzf epsagon-python.tar.gz -C epsagon-python --strip-components=1
cd epsagon-python && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 2f7612da537e4c1c3186c25e2b2ea5573f86548d599d4b05e6ce86af75d788b3
```

## Build the guest image (linux/amd64)

```bash
docker build --platform linux/amd64 -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:epsagon-python-b985d84 recipes/epsagon-python
```

On arm64 hardware the image runs under emulation. Its first run can be slow, so give `ow-curate draft` a longer
`--timeout`.

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and Travis go to 3.8).
- **pytest 7.0.1**: `requirements-dev.txt` does not pin pytest.
- **Requirements**: `requirements.txt`, plus the packages from `requirements-dev.txt` that the tests import: `mock`, `Flask`, `django` and `requests`. `boto3`, `tox` and `pylint-quotes` are not installed: no test imports them.
- **linux/amd64**: `backports-zoneinfo` 0.2.1, which Django needs on Python 3.8, has no arm64 wheel, and the slim image has no compiler.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
