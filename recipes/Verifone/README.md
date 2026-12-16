# Recipe: Verifone at 5509c08

A reviewed, reproducible guest environment for `vilkasgroup/Verifone` at revision `5509c08767a9b482cfe5a9572854cf4c73ad6c02`. iPFlakies records
a victim with a recorded polluter at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417),
CC BY 4.0). It was reached at position 76 of the pre-registered screening sample
([ADR 0008](../../docs/decisions/0008-pre-registered-screening.md)).

The project's license is MIT. Its source is not part of this repository: the recipe holds identifiers,
digests and a dependency lock only.

## Fetch and verify the source

```bash
rev=5509c08767a9b482cfe5a9572854cf4c73ad6c02
mkdir -p workspaces && cd workspaces
curl -fsSL -o Verifone.tar.gz "https://codeload.github.com/vilkasgroup/Verifone/tar.gz/$rev"
mkdir Verifone && tar -xzf Verifone.tar.gz -C Verifone --strip-components=1
cd Verifone && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect 342f3294d4fbf2020030693a16725e2153d8886fb32caa60743922b00f3f6d39
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.7-slim@sha256:b53f496ca43e5af6994f8e316cf03af31050bf7944e0e4a308ad86c001cf028b \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:Verifone-5509c08 recipes/Verifone
```

## Environment choices (the screening protocol's rules)

- **Python 3.7**: the newest version the project declares (classifiers go to 3.7; tox and Travis run 3.6).
- **pytest 7.0.1**: the project pins none; its suite is `unittest`.
- **Requirements**: `Pipfile.lock`'s pins for what the code uses: `requests`, `pycountry`, `pycryptodome` and their dependencies `certifi`, `chardet`, `idna` and `urllib3`. `pyasn1` and `rsa`, which nothing imports, are not installed.
- **No credentials**: the tests read service credentials from the environment, and the project's `.env_settings.sh` leaves them empty. None is passed.
- **Collection**: limited to `tests`, `setup.py`'s `test_suite` (`ow-curate draft --path`).
- **Scratch-copy workspace**: from position 10 the protocol drafts every incident with a writable copy of the source
  ([ADR 0009](../../docs/decisions/0009-scratch-copy-workspace.md)). The incident records the workspace.
- Requirements are resolved with `uv pip compile --exclude-newer 2022-02-20` for Linux and hash-locked.
