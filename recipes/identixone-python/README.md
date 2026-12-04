# Recipe: identixone-python at 232e5df

A reviewed, reproducible guest environment for `identixone/identixone-python` at revision
`232e5dfcf98ebe91a3ed433a265be161ee965a5e` (release 0.1.6.3, 2019-09-10). iPFlakies records four order-dependent
pairs at this revision ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417), CC BY 4.0).

The project is MIT-licensed. Its source is still not part of this repository: the recipe holds identifiers,
digests and a dependency lock only, and `source.json` records the archive and tree digests to verify a download.

## Fetch and verify the source

```bash
rev=232e5dfcf98ebe91a3ed433a265be161ee965a5e
mkdir -p workspaces && cd workspaces
curl -fsSL -o identixone-python.tar.gz "https://codeload.github.com/identixone/identixone-python/tar.gz/$rev"
mkdir identixone-python && tar -xzf identixone-python.tar.gz -C identixone-python --strip-components=1
cd identixone-python && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256
# expect d61c75cd877c22c23e78750ff7a4d11e0ea237bea149038f38b35f765201a7c1
```

## Build the guest image

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=python:3.6-slim@sha256:2cfebc27956e6a55f78606864d91fe527696f9e32a724e6f9702b5f9602d0474 \
  --build-arg LOCK=requirements.txt \
  -t orderwitness-guest:identixone-232e5df recipes/identixone-python
```

## Environment choices

- **Python 3.6.** The project's CI ran `tox` on Python 3.5 and 3.6, and `setup.py` lists the same versions.
- **pytest 5.2.1**, as pinned in the project's `requirements.txt`, which its `tox` environment installs.
- **requests 2.22.0.** `install_requires` asks for `requests>=2.0.0`. 2.22.0 was the current release when 0.1.6.3
  shipped.
- **Transitive dependencies** were resolved to the newest releases that still support Python 3.6. They are
  hash-locked in `requirements.txt` but are not contemporary with the revision.
- The rest of `requirements.txt` (Sphinx, tox, twine, flake8, watchdog and others) is development tooling that the
  tests never import, so it is not installed.
- The tests mock every HTTP call, so they run with networking disabled. Their CI set `PYTHONPATH` to the project
  root, which pytest's root-directory handling already provides.
