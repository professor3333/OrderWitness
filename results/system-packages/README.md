# A project whose tests run `git`, before and after

[ACTUAL RESULT, 2026-12-29, exploratory] dzonegit's tests run `git` and `named-compilezone`. In screening the guest had
neither program, so the recorded victim failed alone.
[ADR 0055](../../docs/decisions/0055-system-packages-in-guest-images.md) lets a recipe lock Debian packages for its image.
This page repeats the attempt.

**This is a secondary analysis, made after seeing why screening failed.** The pre-registered yield stays 71 of 154, and
position 101 keeps its recorded outcome. The incident is not part of the benchmark or the
[locked evaluation set](../../benchmark/locked/README.md).

## It now reproduces

The same source revision and Python lock as in screening, with `git`, `bind9utils` and what they need added under them:
28 Debian packages ([recipe](../../recipes/dzonegit/README.md)). The code was at `de0d95c`, and every replay ran in a
scratch copy.

| # | Project | Tests collected | Victim | Polluter | Outcome |
|--:|:--|--:|:--|:--|:--|
| 101 | `oskar456/dzonegit` | 21 | `test_get_head` | `test_check_updated_zones` | no incident: this polluter fails without an earlier test |
| 101 | `oskar456/dzonegit` | 21 | `test_get_head` | `test_check_whitespace_errors` | **confirmed** |

The [confirmation](confirmations/dzonegit-get-head.json) is 3 passes of the victim alone and 3 target failures after a
reconstructed order. Both pairs' outcomes are in [`attempts.json`](attempts.json). The first polluter compares against
`HEAD~`, so it needs a commit that another test makes.

The attempts ran on arm64. The recipe's amd64 image was built too, and
[the same incident confirms on it](confirmations/dzonegit-get-head-amd64.json).

The failure's message holds a commit hash, so its recorded fingerprint differs in every run. Matching does not use it: a
target failure is the same phase, exception type and line.

## The incident as a job

With the fixed policy and no model, [the job](dzonegit.job.json) found the same polluter in 9 replays. It claims **the pair
only**, because the observation named no changed attribute, and the verifier was not asked.

Read from the source afterwards, not tested: both tests share one Git repository on disk for the session, and the victim
expects it to have no commit yet. The polluter commits to it. That is a change on disk, which no handle can hold.

## Limits

- One project, chosen by the limit that blocked it.
- On amd64 only the confirmation was repeated, under emulation.
- Four screened projects had no image because a dependency needs a compiler (#42, #57, #66 and #131). A system lock
  can supply one: [the repeated attempts](../system-compilers/README.md).
