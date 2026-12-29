# ADR 0055: A recipe can lock Debian packages under its Python environment

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

A recipe locks Python packages only. dzonegit (screening position 101) runs `git` from its tests, and its CI also
installs `bind9utils`; the guest image has neither, so its victim failed alone. Four more positions (42, 57, 66 and 131)
have no image at all, because a dependency is published only as source that needs a compiler.

Debian's normal mirrors drop a version when a newer one arrives, so `apt-get install git=VERSION` stops working within
months. And 87 recipes are tied by digest to the Containerfile they were built from.

## Decision

**A recipe may hold a `system.lock`: every Debian archive to add, by its path in Debian's dated snapshot archive and its
SHA-256.** It covers amd64 and arm64, because the hosted runner and the development machine differ.

**`ow-curate system-lock` writes it.** It runs `apt` in the recipe's own base image against one snapshot, so the
signature on the package lists is checked with that image's keys, and records what `apt` would fetch beyond what the
base already holds. The snapshot is the one the base image was built from, which its `apt` sources name, so nothing in
the base changes.

**The packages go in a layer under the guest image.** `images/guest/System.Containerfile` downloads the archives, checks
each SHA-256 and installs exactly those files, with no package lists to resolve anything else from. The unchanged
Containerfile then builds on that layer. The recipe's inventory records the lock and this Containerfile.

**Only what the project's CI had goes in:** what its configuration installs, and a program the CI
machine provided that its tests call or its dependencies need to build.

## Consequences

- Recipes without a lock build as before, and their images' inputs and inventories stay valid.
- The system layer comes first, so it can supply a compiler for the Python dependencies. The compiler
  then stays in the image. With one, [all four build](../../results/system-compilers/README.md).
- More programs in a guest are more for a hostile test to use. The replay boundary does not depend on their absence:
  the user, network, seccomp and resource limits are the same.
- Building such an image depends on snapshot.debian.org. A changed file is refused; an unreachable one fails the build.
- Screening outcomes stay as recorded, and the
  [repeated attempt](../../results/system-packages/README.md) is a secondary analysis.

## Alternatives considered

- **Add `git` to the one Containerfile.** Rejected. Every recipe's inventory would go stale and every image would change
  for one project.
- **Pin versions and install from a snapshot in the build.** Rejected. It resolves at build time; a list of digests
  says exactly what goes in, as `--require-hashes --no-deps` does for Python.
- **Use the full `python:X` image, which has `git` and a compiler.** Rejected. It adds hundreds of packages and still has
  no `bind9utils`.
