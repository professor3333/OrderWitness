# Recipe: ColonyScanalyser at 38034b7

A reviewed, reproducible guest environment for `Erik-White/ColonyScanalyser` at revision
`38034b7d62a7c4f72a9f6981d0218c23f22cc7c8`. iPFlakies records 2 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
102 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is GPL-3.0. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=38034b7d62a7c4f72a9f6981d0218c23f22cc7c8
mkdir -p workspaces && cd workspaces
curl -fsSL -o ColonyScanalyser.tar.gz "https://codeload.github.com/Erik-White/ColonyScanalyser/tar.gz/$rev"
mkdir ColonyScanalyser && tar -xzf ColonyScanalyser.tar.gz -C ColonyScanalyser --strip-components=1
cd ColonyScanalyser && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect c7b83fe04113591e53b240af39f140b30fa482aacf4ffafd14b36259a451b513
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:ColonyScanalyser-38034b7 recipes/ColonyScanalyser
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version its GitHub workflow tests (`python_requires` is `>=3.7`).
- **pytest 7.0.1**: the project pins none.
- **Requirements**: `setup.py`'s install requirements: numpy, matplotlib, scikit-image and webcolors. Its `importlib-metadata` applies only before Python 3.8.
- **Source root `src`**: the package lives only under `src/`, and the project's workflow makes it importable with `pip install -e .`. The guest never installs a project, so the incident names `src` as a source root ([ADR 0050](../../docs/decisions/0050-source-roots.md)). Screening had no such option, and collected no test.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
