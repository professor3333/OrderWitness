# Recipe: authnzerver at bc735a1

A reviewed, reproducible guest environment for `waqasbhatti/authnzerver` at revision `bc735a1c9e1c084c40854a539a000d69a50ed486`. iPFlakies records
two victims with recorded polluters at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 20 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=bc735a1c9e1c084c40854a539a000d69a50ed486
mkdir -p workspaces && cd workspaces
curl -fsSL -o authnzerver.tar.gz "https://codeload.github.com/waqasbhatti/authnzerver/tar.gz/$rev"
mkdir authnzerver && tar -xzf authnzerver.tar.gz -C authnzerver --strip-components=1
cd authnzerver && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 60b06b573b25ee526f322557b6bc052bc4efa72652afff3b5ace3f0baa1a1711
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:authnzerver-bc735a1 recipes/authnzerver
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and GitHub Actions test 3.6 to 3.8).
- **pytest 7.0.1**: `test-requirements.txt` asks for `pytest>=5.0`, which is not a pin.
- **Requirements**: `requirements.txt` (the install requirements), plus `aiosmtpd` from `test-requirements.txt`, which the email tests import. `requests-mock` is not installed: no test imports it.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
