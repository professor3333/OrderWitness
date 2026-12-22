# ADR 0037: Running a captured delivery as a job

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0034](0034-fetching-a-recorded-stream.md), [ADR 0036](0036-commit-snapshots.md)

## Context

A recorded delivery now gives an incident (`ow fetch`) and the source of its commit (`ow snapshot`), both kept beside
the ledger under their digests. `ow investigate` can already run them: the snapshot is its `--project`, the incident
file its `--incident`, and the owner names the guest image with `--container`. Nothing yet ties the three together.
Each path has to be copied by hand from status output, and nothing checks that the image still suits the commit. A
project's image holds its locked dependencies. When a commit changes them, the old image replays it with the wrong
packages. The victim then fails to import or collect, and the job reports a reproduction problem that is really a
stale image.

The blueprint asks for "one approved Linux image per project", built from reviewed, pinned locks, and recorded by
digest. Every image so far was approved for one curated revision, by its recipe.

## Decision

**`ow investigate --delivery ID` runs a captured delivery's incident against its commit's snapshot,** in the same
ledger, on the image the owner approved for that repository. It replaces `--project`, `--incident` and
`--container`, and takes every other option of a job as before, such as the model and the policy.

**The owner approves an image per repository in a profiles file.** It is JSON the owner writes, like the allowlist,
and it is kept apart from the allowlist because one says who may report and the other how to run them. Each entry
names a repository by ID and full name, the image by its content ID (`sha256:` and 64 hex digits), and the files the
image's dependencies were built from, each with its SHA-256. An image ID changes whenever an image is rebuilt. A tag
does not, so a profile never names one.

**A delivery is admitted only if everything it needs is what was recorded and approved.** Each refusal stops the
command with exit status 2, before any run is admitted, and records nothing:
- the delivery was captured, and its incident file's SHA-256 is the recorded digest;
- its commit was snapshotted, and the tree is present with the recorded digest (the job computes it anyway);
- a profile names the delivery's repository, by both ID and name, and its image exists on this machine;
- every file the profile lists is in the tree with the recorded SHA-256. A file that is missing or changed means the
  commit changed what the image was built from, and the refusal names the file.

**The job is an ordinary job.** It is bound to the snapshot's tree digest, the image ID and the policy, like every
other job, and its incident keeps the `captured` provenance. Its report, verification, bundle and check follow the
same path as a curated incident's.

## Alternatives considered

- **Put the image in the allowlist.** It would mix the decision of who may report with how their runs are replayed,
  and a change to one would put both under review again.
- **Name the image by tag.** A tag can point at a rebuilt image without anything in OrderWitness noticing. The
  verifier and the ledger already bind jobs to image IDs.
- **Build an image for each commit.** The blueprint builds dependencies once, in a separate build guest behind a
  package-mirror allowlist. Building on every delivery would bring network access and package resolution into the
  intake path. A changed dependency file is refused instead, and the owner builds and approves the next image.
- **Let a stale image run and report what happens.** The victim would fail to collect or import, and the job would
  close as not reproducible. That spends replays and blames the incident for the image.

## Consequences

- From a recorded delivery, `ow fetch`, `ow snapshot` and `ow investigate --delivery` run a job with no paths copied
  by hand, and refuse to run one on an image built for other dependencies.
- A commit that changes a listed dependency file waits until the owner builds an image from it and updates the
  profile.
- The profile lists only the files the owner names. A dependency declared somewhere the profile does not list is not
  checked. The guide says to list every file the image was built from.
- Deliveries are still run by hand, one command per delivery. A worker that admits them as they arrive is separate.
