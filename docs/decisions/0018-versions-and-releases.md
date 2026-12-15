# ADR 0018: Versions, tags and releases

- **Status:** Accepted; amended 2026-12-15 (releases are no longer marked as pre-releases)
- **Date:** 2026-12-14

## Context

The project reached sixty-six merged pull requests with no tags or releases, and the package version stayed at
`0.0.1` from the first commit. Without them, a reader cannot name the code a result came from by anything shorter than
a commit, cannot install a known build, and cannot see what changed between two points.

The planned release process starts a workflow from a version tag. The workflow runs the whole suite, builds and
installs the package in a clean environment, replays the signed demo bundles, and publishes a GitHub Release. Before
`v1.0.0`, a second clean machine must also reproduce the demo, and the release evaluation must pass its acceptance
gates. That bar is for 1.0. It is no reason to publish nothing before it.

## Decision

**Versions follow Semantic Versioning, and every 0.x version is a pre-release.**
- A finished milestone or major feature raises the minor version.
- Fixes alone raise the patch version.
- `v1.0.0` waits for the blueprint's release gates.
- The package version in `pyproject.toml` is the only source; `ow --version` reports it.

**A tag is `vMAJOR.MINOR.PATCH`, annotated, on a commit already in `main`.**
- It is created after that commit has passed `ci`, and after a hand-started dry run of the release workflow on
  `main` has passed.
- It is never moved or deleted, and neither is a release. A bad release is fixed with a new patch version.

**Every pull request adds its change to `CHANGELOG.md` under Unreleased.** The changelog follows Keep a Changelog.
The release commit moves Unreleased under the new version and its date, and the release notes are that section.

**`release.yml` runs on a version tag, or by hand as a dry run that publishes nothing.** Its build job has only
read access. It:
- refuses a tag that is not on `main` or not the package version, or a version the changelog does not describe;
- runs lint, types and the whole suite, release-only tests included;
- builds the wheel and source distribution, and installs the wheel in a clean environment with locked,
  hash-checked dependencies;
- with that installed CLI, runs the demo job on our own fixture project, replays it from its ledger, and checks
  every published signed verdict against the verifier key.

Only the publish job may write, and only to create the release. The release carries:
- the wheel and source distribution;
- a release manifest: the commit, the job policy version, every prompt's digest, the ledger and bundle schema
  versions, and the verifier key id;
- an archive of every signed verdict and evidence bundle;
- `SHA256SUMS`.

No secret is used, and nothing is published to PyPI.

**Where this differs from the planned workflow:**
- **The demo runs `ow investigate`, not `ow submit`.** `ow submit` is not built yet. The demo is the fixed policy's
  job on our own fixture project, a mechanism claim made with no model call, followed by a replay from the ledger.
- **Bundles are checked by signature, not replayed.** Replaying them needs the upstream sources and the rebuilt
  guest images, which the release workflow does not download. The hand-started `reproduce` workflow replays them on a
  clean runner ([ADR 0010](0010-hosted-reproduction-runner.md)), and it can be run on a release's commit.
- **Signing stays local.** Verdicts are signed by the verifier on the owner's machine, never in a workflow, so the
  release only re-checks the published ones.

## Consequences

- Every result can name the release it came from. A release's assets and manifest identify exactly what was built.
- The first release, `v0.1.0`, covers pull requests #1 to #66.
- A pull request that forgets the changelog leaves the next release's notes incomplete. A unit test requires a
  section for the package version, so a version bump without notes fails CI.
- Pre-releases make no claim beyond what their notes and linked results say. The evidence labels and limitations in
  the README apply to every 0.x release.

## Amendments

- **2026-12-15: from 0.3.0, a release is a regular release, not a pre-release.**
  - GitHub never treats a pre-release as the latest release. With both 0.1.0 and 0.2.0 marked as pre-releases, the
    repository page showed no latest release, and `releases/latest` led nowhere.
  - The major version 0 already says that the interface can change. The flag added no protection that the version
    number, the evidence labels and the README's limitations do not already give.
  - So the workflow no longer passes `--prerelease`. `v1.0.0` still waits for the blueprint's release gates, and a
    release still makes no claim beyond its notes and linked results.
  - 0.1.0 and 0.2.0 stay as they were published: releases are not edited.
  - The notes now end with GitHub's list of the pull requests merged since the previous release, after the changelog
    section. If GitHub cannot build that list, the release is published without it.
