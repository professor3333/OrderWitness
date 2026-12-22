# ADR 0036: Snapshots of a captured delivery's commit

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0033](0033-captured-incidents.md), [ADR 0034](0034-fetching-a-recorded-stream.md)

## Context

`ow fetch` turns a recorded delivery into an incident: the order, victim and signature of a failed CI run on one
commit (ADR 0034). A job replays that incident against the project's source, and every tree so far came from a
curator's recipe, pinned to one revision and checked by its tree digest (ADR 0008). A project's own CI fails on a new
commit each time, so no recipe will ever name it. The blueprint asks for source ingested "without history", from
"content-addressed" snapshots, exported "without `.git`, hooks, submodule auto-fetch, user Git config or CI tokens",
and mounted read-only.

GitHub serves a commit's tree as a gzipped tar archive. [VERIFIED 2026-12-22] on this repository's tarball of
`5005f29`: its global pax header has `comment` set to the full commit SHA, every member is under one top-level
directory, and the members are regular files and directories.

## Decision

**`ow snapshot` downloads the source of every captured delivery's commit that has no snapshot yet,** one commit at a
time, and records the outcome in the ledger before it moves on. A commit is keyed by its repository's ID and its SHA,
so deliveries of the same commit share one snapshot. Only deliveries whose fetch captured an incident are
snapshotted: without an incident there is nothing to replay.

**The token can read one repository's contents and nothing else.** As for a fetch, each commit gets a fresh token
limited to the delivery's repository ID, here with `contents: read`, and it is never stored, printed or logged. A
delivery whose installation the allowlist no longer approves for its repository is skipped.

**The archive must be the commit asked for.** `GET /repos/{name}/tarball/{sha}` must answer `302` with an `https`
location, which is fetched without the `Authorization` header and read up to 64 MiB. It is decompressed to a staging
file of at most 256 MiB, which bounds its files' sizes too, before any member is read. Its global pax `comment` must
be the commit's SHA. Then every member is checked before any is written:
- at most 20,000 members, all under one top-level directory;
- each path is relative, at most 1,024 bytes, and has no `.`, `..` or empty part, no backslash and no newline;
- no two paths are the same once case and Unicode normalization are ignored, as macOS's file system ignores them;
- only regular files, directories and symlinks, so no hard links, devices, pipes or sparse files;
- every symlink is relative and points inside the tree, and no member's path passes through a symlink.

These checks do not rely on Python's `data` extraction filter, which still applies when the tree is written: the
controller's Python 3.12.6 predates the fixes in 3.12.11 for ways symlinks could get past that filter.

**A snapshot is stored by its tree digest and made read-only.** It is unpacked without the top-level directory into a
staging directory beside the ledger. Its tree digest is computed as for recipes (`tree.py`), and the directory is
renamed to `LEDGER.snapshots/<tree digest>/` with every file and directory made read-only. A job then names it as its
`--project`, and records the same digest as its source tree. Two commits with the same tree share one directory.

| Code | When |
|:--|:--|
| `snapshotted` | The tree is stored under its digest |
| `wrong_commit` | The archive's pax header names another commit, or none |
| `too_large` | The download, the decompressed archive, the member count or the declared sizes exceed the bound |
| `bad_archive` | Not a gzipped tar, more than one top-level directory, or a member the filter refuses |
| `refused` | GitHub refused the token or the request (401, 403, 404, 410), with the status |

**Only a refusal is tried again.** The ledger keeps every attempt. A commit with a `snapshotted` attempt is done. One
whose latest attempt is `wrong_commit`, `too_large` or `bad_archive` stays so, because the same commit gives the same
archive. One whose latest attempt is `refused` is tried again by the next `ow snapshot`, because the refusal may have
been a permission the owner has since granted. A transport failure (no connection, a timeout, a 5xx or a 429) records
nothing.

**A recorded tree that is missing is fetched again and must match.** Backups leave snapshots out (they are the
project's source, and GitHub can serve them again). When a `snapshotted` commit's directory is missing, `ow snapshot`
downloads it again and keeps it only if its tree digest equals the recorded one. Nothing new is recorded either way,
and a different digest is reported and discarded.

## Alternatives considered

- **Clone the repository.** A clone brings history, remote configuration that names the repository's URL, hooks and
  submodule settings, all of which the blueprint excludes. An archive of one commit holds none of them.
- **The zip archive.** It carries the commit in its comment too, but zip extraction does not apply the `data` filter,
  and symlinks and modes are stored less reliably than in tar.
- **Extract from the stream as it arrives.** A member could be written before a later member showed the archive was
  invalid, leaving a partial tree. Decompressing to a bounded staging file first lets every member be checked before
  any is written.
- **Name a snapshot by its commit.** Jobs and recipes record tree digests, and a digest makes a re-download checkable.
  The commit stays in the ledger beside the digest.
- **Copy snapshots into backups.** A ledger's backup would grow with every commit's source, and the source is the
  project's, which GitHub keeps. The recorded digest makes a re-download as good as a copy.

## Consequences

- With `ow fetch` and `ow snapshot`, a recorded delivery gives everything a job needs except the image: the incident
  and the source of its commit. Which approved image runs a snapshot is still chosen by the owner, as for every job so
  far.
- The App needs a second permission, Contents: read. Each call's token still carries only the permission that call
  needs.
- The project's source is kept on the owner's machine, read-only, and is never published or put in a bundle. Deleting
  a snapshot needs its permissions changed first.
- A commit whose archive was refused for its size or shape cannot be snapshotted, and the ledger says why.
- The archive is `git archive`'s view of the commit. Files marked `export-ignore` in `.gitattributes` are left out and
  `export-subst` files are expanded, so a project that marks files its tests need would be snapshotted without them,
  and replaying the captured order would then fail to collect.
