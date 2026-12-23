# Scans of the recipe image inventories

`[ACTUAL RESULT]` Each directory here is one scan of every recipe's image inventory against the
[OSV](https://osv.dev) database, taken with `ow-curate scan` ([ADR 0045](../../docs/decisions/0045-guest-image-inventory-and-scan.md)).
A scan is true on the day it was taken. A new scan is a new directory, and a published scan is never edited.

## 2026-12-23

[`report.json`](2026-12-23/report.json): taken at 08:37:06Z with OrderWitness 0.8.0, from the 86 inventories committed
beside the recipes (`recipes/*/inventory.cdx.json`).

| Ecosystem | Packages asked about | With an advisory | Advisory records |
|:--|--:|--:|--:|
| PyPI | 455 | 136 | 557 |
| Debian 11 (the Python 3.6 base, 19 recipes) | 74 | 22 | 67 |
| Debian 12 (the Python 3.7 and 3.8 bases, 66 recipes) | 90 | 47 | 447 |
| Debian 13 (the Python 3.9 base, 1 recipe) | 61 | 27 | 264 |
| **All** | **680** | **232** | |

What the numbers are:

- **A package is asked about once,** however many images hold it. PyPI packages are asked by their PEP 503 name and
  version, and Debian packages by their source package and version, as OSV keys Debian advisories.
- **Advisory records are not distinct vulnerabilities.** OSV lists one vulnerability under several IDs: a GitHub
  advisory (`GHSA-…`) and a PyPA one (`PYSEC-…`) for a PyPI package, and a Debian tracker record (`DEBIAN-CVE-…`) with
  a security announcement (`DSA-…`, `DLA-…`) for a Debian one. The report keeps every ID OSV returned.
- **No advisory was read or triaged by hand.** OSV's version matching is taken as it is. Whether a vulnerability can be
  reached in a test replay was not judged.

What they show:

- **Every one of the 86 images has advisories, both in packages its lock pins and in what its base image brings.**
  In every image, `pip`, `setuptools` and `wheel` all have advisories: for example `pip` 21.2.4 in the 19 Python 3.6
  images and `pip` 23.0.1 in the other 67.
- **The most-flagged locked packages are old pins of large libraries,** for example Pillow 8.4.0 (95 records)
  and 9.0.1 (85), Django 3.2.12 (50) and 4.0.2 (40), and Tornado 6.0.4 and 6.1 (37 each).

What this means for OrderWitness: nothing here blocks an image. The images reproduce historical snapshots, and their
old pins are part of what is reproduced. What protects the host from code in an image is the replay boundary: no
network, a read-only root and source, no capabilities, an unprivileged user, and bounded writes
([ADR 0002](../../docs/decisions/0002-container-isolation-for-replays.md)). The scan is recorded so that an image is
approved knowing what it holds.

## Taking a new scan

```bash
uv run ow-curate inventory --check --jobs 3      # the committed inventories still match the built images
uv run ow-curate scan --out results/image-scan/$(date -u +%F)/report.json
```

Only public package names, ecosystems and versions are sent to OSV, with no credentials.
