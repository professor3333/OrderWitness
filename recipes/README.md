# Recipes

A recipe is a reviewed, reproducible guest environment for one project at one revision: what is needed to fetch the
project's source, check it, and build the image its tests run in. No recipe holds the project's source.
[ATTRIBUTION.md](../ATTRIBUTION.md#upstream-projects) lists each project with its revision and license.

## What a recipe holds

| File | What it is |
|:--|:--|
| `source.json` | The repository, revision and license; the archive to fetch and the digest of its unpacked tree, which is the check that matters; the guest image's base by digest, its lock, tag and, when needed, platform; and each requirement left out, with the reason. |
| `requirements.in` | The requirements the lock resolves: what the project's CI installed at that revision, with the changes its README gives. |
| `requirements.txt` | Its hash-locked resolution for the guest's Python on Linux. |
| `system.lock` | Only where the project needs system programs: the Debian archives added under the Python environment, by path and SHA-256 ([ADR 0055](../docs/decisions/0055-system-packages-in-guest-images.md)). |
| `inventory.cdx.json` | The packages in the built image, as a CycloneDX 1.5 document ([ADR 0045](../docs/decisions/0045-guest-image-inventory-and-scan.md)). |
| `README.md` | How the recipe was made: fetching and checking the source, building the image, the test environment the project's CI set, and what was left out and why. |

## Building an image

Every recipe builds from the same [Containerfile](../images/guest/Containerfile), with its own base and lock:

```bash
docker build -f images/guest/Containerfile \
  --build-arg BASE_IMAGE=<base from source.json> --build-arg LOCK=requirements.txt \
  -t <tag from source.json> recipes/<name>
```

A recipe with a `system.lock` first builds [that layer](../images/guest/System.Containerfile), and passes its tag as
`BASE_IMAGE`. A recipe with a `platform` adds `--platform linux/amd64`; its README says which dependency needed it.
`make reproduce` fetches each source a published bundle needs, checks its tree digest, builds its image and replays
the bundle ([guide](../docs/operations/second-machine.md)). `ow-curate inventory NAME` reads a built image's packages
again, and a test fails while a recipe's lock, base, Containerfile or tag differs from those its inventory was read
from.

## The recipes

86 recipes come from the pre-registered screening ([ADR 0008](../docs/decisions/0008-pre-registered-screening.md),
[results](../results/screening/README.md)), each for a repository it drew. The other two, parse_it and
identixone-python, came first, in milestone 0.

| Guest Python | Recipes |
|:--|--:|
| 3.6 | 19 |
| 3.7 | 27 |
| 3.8 | 41 |
| 3.9 | 1 |
| **All** | **88** |

13 are built for `linux/amd64`, under emulation on an arm64 machine. In each, a dependency had no arm64 wheel for the
guest's Python, and building it from source failed or left out a native library it loads, so the screening protocol's
one amd64 retry built the image. Each of their READMEs names the dependency.
