# Recipe: atlasclient at 02b3e7d

A reviewed, reproducible guest environment for `jpoullet2000/atlasclient` at revision
`02b3e7d9a6596d1123fc22b6bfed08d60105d19e`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
81 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)), where
no recorded pair reproduced. It serves the locked evaluation set
([ADR 0023](../../docs/decisions/0023-locked-evaluation-set.md)).

The project's license is Apache-2.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=02b3e7d9a6596d1123fc22b6bfed08d60105d19e
mkdir -p workspaces && cd workspaces
curl -fsSL -o atlasclient.tar.gz "https://codeload.github.com/jpoullet2000/atlasclient/tar.gz/$rev"
mkdir atlasclient && tar -xzf atlasclient.tar.gz -C atlasclient --strip-components=1
cd atlasclient && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect c18be1866bc89f43dca8d3e98e91d4bc21e61c779a40dcd168fcc2826bd27848
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:atlasclient-02b3e7d recipes/atlasclient
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version in the classifiers, tox and Travis.
- **pytest 4.6.3**: the pin in `test_requirements.txt`.
- **Requirements**: `six`, `Click` and `requests` from `requirements.txt`, and `pytest_mock`, whose fixture the tests
  use. The coverage and release tools are never imported, so they are not installed.
- **Collection** is limited to `tests`, as in tox's coverage environment.
- **Scratch-copy workspace**: the incident records that its tests run in a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)).
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
