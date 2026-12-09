# Recipe: webssh at 51d527f

A reviewed, reproducible guest environment for `huashengdun/webssh` at revision `51d527fe75a62aed239126a6697749a30baecb30`. iPFlakies records
nine victims with one polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 44 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project is MIT-licensed. Its source is not part of this repository: the recipe holds identifiers, digests
and a dependency lock only.

## Fetch and verify the source

```bash
rev=51d527fe75a62aed239126a6697749a30baecb30
mkdir -p workspaces && cd workspaces
curl -fsSL -o webssh.tar.gz "https://codeload.github.com/huashengdun/webssh/tar.gz/$rev"
mkdir webssh && tar -xzf webssh.tar.gz -C webssh --strip-components=1
cd webssh && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 446a9ac0af26bb267a5d9111f67c2a300e21170707c4b8647a3a9625b9fd10f6
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.8-slim@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:webssh-51d527f recipes/webssh
```

## Environment choices (the screening protocol's rules)

- **Python 3.8**: the newest version the project declares (classifiers and Travis go to 3.8).
- **pytest 7.0.1**: Travis installs pytest unpinned.
- **Requirements**: the pins in `requirements.txt` for Python 3, `paramiko` 2.7.1 and `tornado` 6.0.4. Coverage and lint tools are not installed; `mock` is for Python 2.7 only.
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
