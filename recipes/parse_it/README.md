# Recipe: parse_it at 886d7de

A reviewed, reproducible guest environment for `naorlivne/parse_it` at revision
`886d7de0e74e67edc136411a5220e35c1149e743`. iPFlakies records an order-dependent pair at this revision
([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0).

The project is LGPL-3.0 and its source is **not** part of this repository. This recipe holds only identifiers,
digests and a dependency lock. `source.json` records the archive and tree digests to verify a download.

## Fetch and verify the source

```bash
rev=886d7de0e74e67edc136411a5220e35c1149e743
mkdir -p workspaces && cd workspaces
curl -fsSL -o parse_it.tar.gz "https://codeload.github.com/naorlivne/parse_it/tar.gz/$rev"
mkdir parse_it && tar -xzf parse_it.tar.gz -C parse_it --strip-components=1
cd parse_it && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 1197c93e6f7e2842a2db89000e6f412caaafe9853b1a0ea07c3098d6ea122dec
```

GitHub does not guarantee byte-identical archives over time, so the tree digest is the check that matters. The
archive digest in `source.json` is recorded for reference.

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:parse_it-886d7de recipes/parse_it
```

`requirements.in` is the project's own `requirements.txt` at this revision plus `pytest==6.2.5`.
`requirements.txt` is its hash-locked resolution for Python 3.8 on Linux.

## Test environment

The project's tests read fixture files through `TEST_FILES_LOCATION`, relative to the working directory. Its CI
(`.travis.yml` at this revision) set `TEST_FILES_LOCATION=test/test_files` and ran from the repository root.
Incidents for this recipe declare that variable in `runner.environment`. The encrypted deploy secrets in the same
file are not carried over.

## Deviations from the project's environment

- `codecov==2.1.8` is excluded. It is no longer available from PyPI, and it only uploads coverage reports;
  neither parse_it nor its tests import it.
