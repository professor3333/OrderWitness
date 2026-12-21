# Recipe: dynamic-conf at 42257f0

A reviewed, reproducible guest environment for `jnoortheen/dynamic-conf` at revision
`42257f06a66765ac4f5de1c6a4637f4db779c5ab`. iPFlakies records 5 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
151 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=42257f06a66765ac4f5de1c6a4637f4db779c5ab
mkdir -p workspaces && cd workspaces
curl -fsSL -o dynamic-conf.tar.gz "https://codeload.github.com/jnoortheen/dynamic-conf/tar.gz/$rev"
mkdir dynamic-conf && tar -xzf dynamic-conf.tar.gz -C dynamic-conf --strip-components=1
cd dynamic-conf && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect ab13bcc2f9812f10decc7a2156958a29e15ff8decad4922a59286a076c2840e2
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:dynamic-conf-42257f0 recipes/dynamic-conf
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (tox's `py38`; `pyproject.toml` asks for `^3.6`).
- **pytest 5.4.2, with the versions `poetry.lock` pins.**
- **Requirements**: the `poetry.lock` pins of what the package and its tests import: `six`, and pytest with the dependencies it needs on Python 3.8. `pytest.ini` names IPython's debugger as `--pdbcls`, which pytest loads only when a debugger opens, so IPython is not installed. Nor are `pytest-cov`, `coverage`, `tox`, `sniffer`, `pyinotify` and `nose`, which run, watch or report and which nothing imports.
- **Collection is limited to `tests`**, as tox runs `pytest tests/`.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
