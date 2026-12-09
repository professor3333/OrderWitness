# Recipe: clashogram at 5b8cc18

A reviewed, reproducible guest environment for `mehdisadeghi/clashogram` at revision `5b8cc18adfc92ad381040ee25b750df462122939`. iPFlakies records
one victim with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 50 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=5b8cc18adfc92ad381040ee25b750df462122939
mkdir -p workspaces && cd workspaces
curl -fsSL -o clashogram.tar.gz "https://codeload.github.com/mehdisadeghi/clashogram/tar.gz/$rev"
mkdir clashogram && tar -xzf clashogram.tar.gz -C clashogram --strip-components=1
cd clashogram && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 9605b232ab6591b2b594b5c3a01c4ce80742e827275744bd75ea64781d8e47f4
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:clashogram-5b8cc18 recipes/clashogram
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the only version Travis runs.
- **pytest 7.0.1**: the flit test extra does not pin pytest.
- **Requirements**: the flit `requires` (as in `requirements.txt`): requests, jdatetime, pytz, python-dateutil and click. The `i18n` extra (`babel`) is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
