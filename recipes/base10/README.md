# Recipe: base10 at 93577e8

A reviewed, reproducible guest environment for `mattdavis90/base10` at revision
`93577e85215e4cd7f02a504ff6a23501d56a1748`. iPFlakies records 4 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
112 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=93577e85215e4cd7f02a504ff6a23501d56a1748
mkdir -p workspaces && cd workspaces
curl -fsSL -o base10.tar.gz "https://codeload.github.com/mattdavis90/base10/tar.gz/$rev"
mkdir base10 && tar -xzf base10.tar.gz -C base10 --strip-components=1
cd base10 && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 5fd4a89d69b3cc5d6744db84bb024c7ef65f47909493513d55ff045e4718b02b
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:base10-93577e8 recipes/base10
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest version the project declares (the classifiers, tox and Travis).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `six`, the only install requirement. `pytest-cov` and `coverage` measure coverage, and `docutils`, `pygments` and `yapf` check style and documentation; the tests never import them, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
