# Recipe: myr-base at 56e347b

A reviewed, reproducible guest environment for `Vnet-as/myr-base` at revision `56e347b4f4d70f53a6afe55e96c1f9e35f5454eb`. iPFlakies records
one victim with two polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 51 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is declared MIT in its `setup.cfg` (the repository has no license file). Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=56e347b4f4d70f53a6afe55e96c1f9e35f5454eb
mkdir -p workspaces && cd workspaces
curl -fsSL -o myr-base.tar.gz "https://codeload.github.com/Vnet-as/myr-base/tar.gz/$rev"
mkdir myr-base && tar -xzf myr-base.tar.gz -C myr-base --strip-components=1
cd myr-base && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 8404faa7b2d169885fecd122903077eda57a3bfff7d7a75c4f56796b5baafcf4
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:myr-base-56e347b recipes/myr-base
```

## Environment choices (the screening protocol's rules)

- **Python 3.6**: the newest numbered version Travis runs (it also runs `nightly`).
- **pytest 6.0.1**: the project's pin in `test-requirements.txt`.
- **Requirements**: the pins of `requirements.txt` (celery 4.4.7) and `test-requirements.txt` (mock 4.0.2, pytest-mock 3.2.0). Coverage tools are not installed.
- **Collection**: limited to `tests` (`ow-curate draft --path`), as Travis runs it.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
