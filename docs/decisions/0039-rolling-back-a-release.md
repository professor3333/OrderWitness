# ADR 0039: Rolling back a release

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0012](0012-job-ledger.md), [ADR 0018](0018-versions-and-releases.md),
  [ADR 0028](0028-ledger-backup-and-restore.md)

## Context

The blueprint asks that a bad release be rolled back to the last approved policy and image pair, that releases and
tags never be moved or deleted, and that rollback be rehearsed and timed, not only written down. Milestone 6 lists a
rollback demonstration beside the check and backups.

Three things change between releases, and a rollback has to account for each:
- **The code.** It carries the job policies, prompts and model pins, and the recipes that pin each guest image by
  digest. These belong to the release, so rolling the release back rolls the pair back with it.
- **The ledger.** Its schema moves forward. Release 0.5.0 reads schema 1, and the code since reads schemas 1 to 6,
  migrating an older ledger as it opens it.
- **Published evidence.** Signed verdicts and bundles are checked with the verifier's public key and replayed by
  whichever release runs them.

## Decision

**A rollback reinstalls the previous release from its GitHub release assets, checked against its `SHA256SUMS`.**
Nothing is rebuilt from source, and no tag or release is touched. A fix after a rollback rolls forward as a new patch
release.

**Ledgers only move forward.** A release refuses a ledger whose schema is newer than the one it reads. It refuses
before writing anything, and the file is left as it was. After a rollback, a ledger the newer release wrote is kept
aside, unopened, and the older release starts a new one. To roll the data back too, take `ow backup` before upgrading
and restore it with the older release. Release 0.5.0 predates `ow backup`, so rolling back to it can only start a new
ledger. The newer ledger is opened again after rolling forward, and its jobs replay from their record.

**Evidence does not depend on the release.** A signed verdict checks against the public key alone. A bundle replays
with any release that knows its schema, and a release refuses a newer schema with a clear message.

**The rehearsal** runs from a clean worktree of this commit against the previous release, 0.5.0. It times each step
and records the result in `results/rollback/`. It must show all of the following:
1. The downloaded wheel matches the release's `SHA256SUMS`, and installs in an environment of its own.
2. This commit runs the parse_it job to its mechanism claim, and the ledger it writes is at schema 6.
3. Release 0.5.0, given that ledger for the same job, refuses it, naming the schema, and does not run the job. The
   ledger's files have the same digests before and after.
4. Release 0.5.0 runs the same job in a new ledger to the same claim: the same polluter, handle and claim level.
5. Release 0.5.0 replays three published bundles to their signed verdicts: the parse_it claim, the parse_it control
   (order witness only, a partial verdict) and the config-better claim. It uses the images rebuilt from their
   recipes, as `make reproduce` does.
6. Rolling forward, this commit opens its ledger again and replays the job from the record, with the same steps.

If any of these fails, the record says so and nothing is rerun to hide it.

Before this was written, three things were tried once in a scratch directory: downloading and checking the 0.5.0
wheel, installing it, and giving it an empty schema 6 ledger, which it refused with exit 2. No job and no replay ran.

## Alternatives considered

- **A downgrade migration in each release.** Each release would have to know how to undo every later schema, which
  it cannot do, because the later schemas did not exist when it was released. Refusal is the only rule an older
  release can keep.
- **Moving the `Latest` release back to the previous tag.** GitHub's `Latest` marker is the project's public pointer,
  and moving it would hide a release that was published. A bad release is followed by a fixed one, and the notes say
  why.
- **Rolling back by checking out an older commit.** It works for a developer, but the releases are what users
  install, and rehearsing on them tests the assets themselves.

## Consequences

- `docs/operations/rollback.md` gives the procedure, and the rehearsal record shows how long each step took on this
  machine.
- A release whose ledger schema changes says so in its changelog, because an upgrade then cannot be undone on the same
  ledger without a backup.
