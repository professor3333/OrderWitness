# ADR 0045: Every guest image has an inventory, and the inventories are scanned

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0002](0002-container-isolation-for-replays.md)

## Context

The blueprint asks that a project's build be reviewed, its lockfile pinned, its hashes verified, its resulting
inventory scanned and its image digest recorded before the image is approved. The first three steps have been done
since milestone 0. Each recipe pins its base image by digest and installs a hash-locked requirements file with
`--require-hashes --no-deps`, and every receipt names the content-addressed image ID it ran in. The last two steps
are missing ([#189](https://github.com/professor3333/OrderWitness/issues/189)). Nobody has listed what is installed
in the 86 recipe images, and nobody has checked that list against known advisories.

Two facts shape the answer:

- **An image ID changes on every rebuild, but its contents do not.** A rebuild gets a new ID because layers carry
  timestamps. What is installed depends only on the base digest, the lock and the Containerfile, which add no
  network-resolved package. So an inventory belongs to a recipe, keyed by those three inputs, not to an image ID.
- **Guests run offline, and a vulnerability database changes daily.** A scan needs the network and is true only on
  the day it was taken. It cannot happen in a replay, and it cannot be part of a recipe.

## Decision

**An inventory is read from inside the image.** A dependency-free script that parses under Python 3.6, as the recorder
does, runs in the image under the replay boundary: no network, read-only root, an unprivileged user and no
capabilities. It reads:

- the `Name` and `Version` of every distribution on `sys.path` (`*.dist-info/METADATA` and `*.egg-info`);
- every installed Debian package in `/var/lib/dpkg/status`, with its version, architecture and source package;
- the interpreter version, the machine and the operating system's `ID` and `VERSION_ID`.

It writes JSON to a file the runner made in the output directory, which is bounded as in ADR 0002's amendment of
2026-12-23. The controller refuses a reading over 4 MiB and validates it against a strict model.

**The inventory is a CycloneDX 1.5 document beside the recipe** (`recipes/NAME/inventory.cdx.json`).

- Python distributions become `pkg:pypi` purls. Debian packages become `pkg:deb/debian` purls with their architecture
  and distribution, and they carry their source package as a property.
- The document has no timestamp and no serial number, and its components are sorted, so a second reading of the same
  image gives the same bytes.
- Its metadata names the recipe's image tag and records the base digest, the SHA-256 of the lock and of the
  Containerfile, and the platform it was read on. A test fails when a recipe's lock, base or Containerfile no longer
  matches its inventory, so a changed recipe needs a new reading.
- The Debian architecture is the one the image was built for: `arm64` for most images built on this machine, and
  `amd64` for recipes that pin `linux/amd64`. The package versions come from the base digest, which is the same index
  for both architectures.

`ow-curate inventory [NAME ...]` reads the built images and writes the documents. `--check` compares them with what
is committed and writes nothing.

**A scan is a dated reading of the OSV database.** `ow-curate scan` sends the inventories' packages to OSV's batch
query API ([osv.dev](https://osv.dev)): PyPI packages by purl, and Debian packages by source package name and version
in the `Debian:N` ecosystem, because Debian advisories are keyed by source package. Each package is asked once, however
many images hold it. The report records the time of the query, the API, each advisory's ID and its `modified` time,
and which recipes hold each affected package. It goes in `results/image-scan/DATE/`, never in a recipe, and a new scan
is a new directory.

**A finding informs the approval of an image; it does not block it.** These images reproduce historical snapshots, and
their old pins are part of what is being reproduced. What protects the host is the replay boundary, not the absence of
advisories. A finding that matters in a replay, such as a package that could escape the boundary, would be a
boundary question for ADR 0002, not a reason to change a historical lock.

Nothing is sent to OSV except public package names and versions: no source, no project file, no path and no
identifier of this machine or its owner. The query has no credentials.

## Alternatives considered

- **A scanner image such as Trivy or Grype, pinned by digest.** This was the suggestion in #189. Its database still
  has to be downloaded at scan time, so pinning the binary does not make the result reproducible. It would also run a
  third-party binary on the host with network access and, to read an image, access to the engine. Our own client is
  standard-library code, and OSV gathers the advisory sources for both ecosystems: a single query returns GitHub
  (`GHSA-…`) and PyPA (`PYSEC-…`) advisories for a PyPI package and the Debian security tracker's (`DEBIAN-CVE-…`) for a
  Debian one.
- **An inventory taken from the lock instead of the image.** The lock lists what `pip` installed. It does not list
  what the base image brought: `pip`, `setuptools` and `wheel`, and the operating system's packages, which are most
  of each image.
- **SPDX instead of CycloneDX.** Either would do. CycloneDX's JSON with purls is smaller, and OSV and most scanners
  read purls directly.
- **The image ID in the inventory.** It would differ on every machine and every rebuild, and the test that ties a
  recipe to its inventory could never pass on a fresh clone.
- **Signing the inventories.** This was optional in #189. A signature by the owner's key would show who approved an
  image, but nothing reads such an approval yet. The intake profile pins an image ID, which is stronger for a delivery
  job. It is left for when an approval step exists.

## Consequences

- Every recipe carries an inventory, and a changed recipe cannot be committed without a new one.
- The images built on another machine have the same packages at the same versions; only the Debian architecture in the
  purls may differ, and the inventory says which platform it was read on.
- A scan is a snapshot. Advisories published later appear in the next scan, and a published scan is never edited.
- Unpinned base-image contents, such as `pip` and `setuptools` versions, are now visible per recipe.
- The script runs inside guest images, so like the recorder it must keep parsing under Python 3.6, and a test says
  so.
