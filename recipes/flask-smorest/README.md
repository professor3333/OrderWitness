# Recipe: flask-smorest at 02e9e84

A reviewed, reproducible guest environment for `marshmallow-code/flask-smorest` at revision
`02e9e84def5ace80522c76b830fbef9930a28771`. iPFlakies records 16 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
122 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=02e9e84def5ace80522c76b830fbef9930a28771
mkdir -p workspaces && cd workspaces
curl -fsSL -o flask-smorest.tar.gz "https://codeload.github.com/marshmallow-code/flask-smorest/tar.gz/$rev"
mkdir flask-smorest && tar -xzf flask-smorest.tar.gz -C flask-smorest --strip-components=1
cd flask-smorest && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 662f286d2aa82a9cb2783705cd47b12776721fa454f8d3ef67cad02a98c68b6c
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:flask-smorest-02e9e84 recipes/flask-smorest
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (the classifiers, tox and Travis).
- **pytest 7.0.1**: the project only asks for 4.0.0 or later.
- **marshmallow 3**: tox runs Python 3.8 with marshmallow 2 and with 3, and the newer is used ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md), resolution notes).
- **Other requirements**: the install requirements `werkzeug`, `flask`, `webargs` and `apispec`. `pytest-cov` only reports coverage, and `flake8`, `tox` and `bumpversion` are development tools, so they are not installed.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
