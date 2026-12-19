# Recipe: docker-pretty-ps at 2fcc9db

A reviewed, reproducible guest environment for `politeauthority/docker-pretty-ps` at revision
`2fcc9db4e391df2b96ccc2e967b41b6263fdcc2d`. iPFlakies records 3 victims with recorded polluters at this
revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0). It was reached at position
114 of the pre-registered screening sample ([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=2fcc9db4e391df2b96ccc2e967b41b6263fdcc2d
mkdir -p workspaces && cd workspaces
curl -fsSL -o docker-pretty-ps.tar.gz "https://codeload.github.com/politeauthority/docker-pretty-ps/tar.gz/$rev"
mkdir docker-pretty-ps && tar -xzf docker-pretty-ps.tar.gz -C docker-pretty-ps --strip-components=1
cd docker-pretty-ps && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 5b7f5d895c419a5888370734387bf9942857179aa9f5fee87d6c59b264a9217a
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:docker-pretty-ps-2fcc9db recipes/docker-pretty-ps
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the protocol's choice when nothing is declared. The classifiers name only Python 3, and there is no CI configuration.
- **pytest 7.0.1**: the project pins none.
- **Requirements**: the project has none.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
