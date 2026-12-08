# Recipe: terrascan at fd4ca9d

A reviewed, reproducible guest environment for `cesar-rodriguez/terrascan` at revision `fd4ca9d23e694185fd5cb9ddf357b52b15adc6ca`. iPFlakies records
one victim with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 25 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is Apache-2.0 licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=fd4ca9d23e694185fd5cb9ddf357b52b15adc6ca
mkdir -p workspaces && cd workspaces
curl -fsSL -o terrascan.tar.gz "https://codeload.github.com/cesar-rodriguez/terrascan/tar.gz/$rev"
mkdir terrascan && tar -xzf terrascan.tar.gz -C terrascan --strip-components=1
cd terrascan && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect bb83548f7f389f07cb34b694cbfe21cf0d529773b6c78c753078a7945a945c39
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:terrascan-fd4ca9d recipes/terrascan
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and GitHub Actions test 3.6 to 3.8).
- **pytest 6.0.1**: the project's pin in `requirements_dev.txt`.
- **Requirements**: `requirements.txt` (`pyhcl`). `flake8` and Sphinx from `requirements_dev.txt` are not installed: no test imports them.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
