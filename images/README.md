# Images

What every guest image is built from. No image is committed or published: each is built locally from these files.

| File | What it is |
|:--|:--|
| [`guest/Containerfile`](guest/Containerfile) | The one Containerfile every guest image is built from: a Python base pinned by digest, a hash-locked test environment installed with `--require-hashes --no-deps`, so nothing is resolved at build time, and an unprivileged user, uid 10001. An image is built once with network access; every replay then runs from it with networking disabled. |
| [`guest/System.Containerfile`](guest/System.Containerfile) | An optional layer under it, for a recipe whose project needs programs such as `git`: the Debian archives its `system.lock` names, each checked against its SHA-256 ([ADR 0055](../docs/decisions/0055-system-packages-in-guest-images.md)). |
| [`seccomp/moby-default-docker-v29.8.2.json`](seccomp/moby-default-docker-v29.8.2.json) | The container engine's default seccomp profile, verbatim from `moby/moby` at tag `docker-v29.8.2` (Apache-2.0), SHA-256 `536529b6…`. The guests' own profile is derived from it. |

## Who builds from the Containerfile

- **The recipes:** each passes its own base and lock ([recipes guide](../recipes/README.md)).
- **The container tests:** their guest, `orderwitness-guest:py312-pytest9.2`, is built from
  [`tests/guests/`](../tests/guests/):

  ```bash
  docker build -f images/guest/Containerfile \
    --build-arg LOCK=py312-pytest9.2.txt -t orderwitness-guest:py312-pytest9.2 tests/guests
  ```

- **`make reproduce`**, which builds the image of each published bundle from its recipe.

## The guests' seccomp profile

`python -m orderwitness.sandbox.seccomp UPSTREAM OUTPUT` removes fourteen syscalls a replay has no use for, such as
`ptrace` and `process_vm_readv`, from the upstream profile. The result ships in the package as
`orderwitness/sandbox/guest-seccomp.json`, a test checks that it is exactly that derivation, and the runner passes it
to every guest ([ADR 0046](../docs/decisions/0046-guest-seccomp-profile.md)). The upstream file is kept here so the
derivation can be checked; [ATTRIBUTION.md](../ATTRIBUTION.md#seccomp-profile) carries its notice.
