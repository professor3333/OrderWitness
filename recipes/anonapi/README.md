# Recipe: anonapi at 5e70dfd

A reviewed, reproducible guest environment for `sjoerdk/anonapi` at revision `5e70dfd9fcb7dcc4e2345a6a153d9530f4886e73`. iPFlakies records
one victim with two polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 43 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=5e70dfd9fcb7dcc4e2345a6a153d9530f4886e73
mkdir -p workspaces && cd workspaces
curl -fsSL -o anonapi.tar.gz "https://codeload.github.com/sjoerdk/anonapi/tar.gz/$rev"
mkdir anonapi && tar -xzf anonapi.tar.gz -C anonapi --strip-components=1
cd anonapi && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 9ed521265a17b8ba41b346f79a013b09a54c5e4dda732a679f073d4b0b493507
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:anonapi-5e70dfd recipes/anonapi
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the classifiers declare (3.6 and 3.7).
- **pytest 5.4.3**: the project's pin in `requirements_dev.txt`.
- **Requirements**: the install requirements, with the versions `requirements_dev.txt` pins for them (Click, tqdm, fileselection, pydicom, tabulate, factory-boy); `pyyaml` and `requests` are not pinned there. The development and documentation tools are not installed.
- **Collection**: limited to `tests` (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
