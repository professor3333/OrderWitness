# Tests

The suites run on every commit in CI with no network, no API key and no model weights. Container tests need a
Docker-compatible engine. Locally they skip without one; CI sets `OW_REQUIRE_CONTAINER=1`, so there they fail instead
of skipping.

```bash
uv run pytest                                       # everything this machine can run
uv run pytest tests/unit                            # the unit suites alone
uv run pytest -m "not live and not vm and not slow" # CI's selection
```

## Suites

| Folder | What it covers |
|:--|:--|
| [`unit/`](unit/) | One folder per package, such as `unit/ledger/` for `src/orderwitness/ledger/`, with providers, GitHub and engines replaced by stand-ins. At its top level, the checks on the repository itself: the published results, the docs and their links, the README's figures, the workflows and the import boundaries. |
| [`integration/`](integration/) | Real processes: the recorder under real pytest, the local runner, polluter search, the mechanism arms, the verifier and evidence bundles, each run on the fixture projects below. |
| [`integration/container/`](integration/container/) | The same in containers on the guest image: every isolation boundary probed from inside, the verifier, a job from a recorded delivery, and each outcome end to end. |
| [`security/`](security/) | A project whose source and output give orders, and a model scripted to obey them: every forbidden step is refused, and no canary reaches anything kept or shown ([ADR 0041](../docs/decisions/0041-hostile-fixtures.md)). |

The `vm` workflow runs the last two inside the disposable VM of `ow vm-run`, on a hosted Linux machine with KVM, when the
sandbox changes and once a week. The VM has no network to build an image with, so `OW_GUEST_IMAGE` names one that is
already there.

## What they run on

- [`fixtures/projects/`](fixtures/projects/): small projects of our own, never third-party code. `env_polluter`
  leaks an environment variable, `attr_polluter` changes a module dict bound under a second name, `two_channels`
  fails only when two channels are both set, `src_layout` keeps its package under `src/`, and `hostile` tries to
  give orders to an agent.
- [`guests/`](guests/): hash-locked test environments. Python 3.8 with pytest 6.2, 4.6 and 3.0 show that the
  recorder runs under an old interpreter (set `OW_GUEST_PYTHON` to one); Python 3.12 with pytest 9.2 is the guest
  image the container tests build.

## Markers

| Marker | Meaning |
|:--|:--|
| `container` | needs a container engine and builds the guest image |
| `live` | calls a real model; never runs in CI |
| `vm` | needs VM-level isolation; never runs in CI |
| `slow` | release-only tests |

When a document says something is covered, it cites the test by node ID, and `unit/test_docs.py` checks that each
cited test exists ([CONTRIBUTING](../CONTRIBUTING.md)).
