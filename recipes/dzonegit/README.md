# Recipe: dzonegit at 8f95208

A reviewed, reproducible guest environment for `oskar456/dzonegit` at revision
`8f952086aa41aee4ebb7432926ed8c6a9211ac9f`. iPFlakies records a victim with a recorded polluter at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
101 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and dependency locks only.

## Fetch and verify the source

```bash
rev=8f952086aa41aee4ebb7432926ed8c6a9211ac9f
mkdir -p workspaces && cd workspaces
curl -fsSL -o dzonegit.tar.gz "https://codeload.github.com/oskar456/dzonegit/tar.gz/$rev"
mkdir dzonegit && tar -xzf dzonegit.tar.gz -C dzonegit --strip-components=1
cd dzonegit && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 61345045fee89255c00a6a0c6866c3f72782265dc67ce0ea6bde298ab6ced82b
```

## Build the guest image

```bash
docker build -f images/guest/System.Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  -t orderwitness-guest:dzonegit-8f95208-system recipes/dzonegit
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=orderwitness-guest:dzonegit-8f95208-system \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:dzonegit-8f95208 recipes/dzonegit
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version in Travis, leaving out `nightly` (`python_requires` is `>=3.5`).
- **pytest 7.0.1**: the project pins none.
- **No other requirements**: `setup.py` names no install requirement.
- **System packages `git` and `bind9utils`**: the tests run `git` and `named-compilezone`. Travis installs `bind9utils`, and its machines come with `git`. `system.lock` holds both and what they need, 28 packages for each architecture, from the Debian snapshot the base image was built from ([ADR 0055](../../docs/decisions/0055-system-packages-in-guest-images.md)). Screening had no such option, and the recorded victim failed alone.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
