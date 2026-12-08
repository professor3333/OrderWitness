# Recipe: sqs-polling at 34d1375

A reviewed, reproducible guest environment for `ohke/sqs-polling` at revision `34d1375cf73e05211c73cd43bdd120ce076181c8`. iPFlakies records
one victim with three polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 39 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=34d1375cf73e05211c73cd43bdd120ce076181c8
mkdir -p workspaces && cd workspaces
curl -fsSL -o sqs-polling.tar.gz "https://codeload.github.com/ohke/sqs-polling/tar.gz/$rev"
mkdir sqs-polling && tar -xzf sqs-polling.tar.gz -C sqs-polling --strip-components=1
cd sqs-polling && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect bf880920bf5955f25dd8095b98c3194a804d0dc735a637139599fac7d5f6dfc9
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:sqs-polling-34d1375 recipes/sqs-polling
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the classifiers declare (the Pipfile names 3.5).
- **pytest 5.2.1**: the project's pin in `Pipfile.lock`.
- **Requirements**: the `Pipfile.lock` pin of the install requirement, `boto3` 1.10.0. `flake8` is not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
