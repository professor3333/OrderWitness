# Recipe: pytidy at 0a0a54b

A reviewed, reproducible guest environment for `taxpon/pytidy` at revision
`0a0a54b80b53dadd8ecc8ff2db42444741b75865`. iPFlakies records 3 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
133 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=0a0a54b80b53dadd8ecc8ff2db42444741b75865
mkdir -p workspaces && cd workspaces
curl -fsSL -o pytidy.tar.gz "https://codeload.github.com/taxpon/pytidy/tar.gz/$rev"
mkdir pytidy && tar -xzf pytidy.tar.gz -C pytidy --strip-components=1
cd pytidy && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect a8e0d491dafe64bdb4e1e3dcfcc0c1b06f02524ac99064afc2c147a682a66efb
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.9-slim@sha256:2d97f6910b16bd338d3060f261f53f144965f755599aab1acda1e13cf1731b1b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:pytidy-0a0a54b recipes/pytidy
```

## Environment choices (the screening protocol's rules)

- **Python 3.9**: Travis's newest entry is `3.9-dev`, a pre-release of 3.9, which the protocol's cap allows. This is the first Python 3.9 guest, on `python:3.9-slim` at 3.9.25, the last release ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **pytest 5.4.1, with the versions `Pipfile.lock` pins for pytest's own dependencies.** `importlib-metadata` and `zipp` are pinned only for Python older than 3.8.
- **No other requirements**: the `Pipfile`'s default section is empty. The rest of its development section formats, lints, type-checks, reports coverage or uploads releases, and nothing imports it, so it is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
