# ADR 0035: An advisory check, always neutral, published once with the owner's approval

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0006](0006-evidence-bundles.md), [ADR 0034](0034-fetching-a-recorded-stream.md)

## Context

A finding is useful where the failure happened: on the commit whose CI went red. The blueprint asks for a GitHub check
that is advisory and neutral, never a substitute for CI. It is posted only with a maintainer's approval bound to the
exact sanitized report, its SHA and an expiry. It carries only the short verdict and an artifact reference, uses
`checks:write` only for this publisher, and is published at most once even when a response is lost.

GitHub's documentation (read 2026-12-22) says only a GitHub App can create a check run, with `checks:write`.
`POST /repos/{owner}/{repo}/check-runs` needs a `name` and a `head_sha`. A `completed` run needs a `conclusion`, one
of which is `neutral`. `external_id` is "a reference for the run on the integrator's system", the output's `title` is
required and its `summary` is at most 65,535 characters. `GET /repos/{owner}/{repo}/commits/{ref}/check-runs` filters
by `check_name`, with `filter=all` and at most 100 per page.

What exists: signed bundles whose report is rendered from the signed verdict (ADR 0006), the owner's review log bound
to the bundle's manifest, and the App, which asks for tokens limited to one repository and one permission (ADR 0034).

## Decision

**The check is rendered from a signed bundle checked against a key the owner trusts, and from nothing else.** Its head
SHA is the verdict's revision and its repository the incident's. The title states the verdict. The summary gives the
polluter and victim node IDs, the handle, each arm's counts, the verifier key ID, the verdict and manifest digests,
and the commands to check and replay the bundle. Bundles hold no source text, messages or values, so neither does the
check. Rendering is deterministic. The **check digest**, a SHA-256 over the canonical JSON of the repository, SHA,
name, title and summary, identifies exactly what would be posted.

**The conclusion is always `neutral`.** A supported mechanism is still advice: the check never passes or fails a
commit, so branch protection can never come to depend on it. A `stale` verdict is not published, because it reports
on no trial.

**Publishing needs the owner's approval of that check digest.** `ow approve-check` records the approval in the ledger:
the check digest, the repository and SHA, who approved, and when it expires, at most 7 days ahead. It refuses a bundle
whose review in force is not `accepted`, so only a finding the owner accepted can be approved. Approvals are
append-only. A later approval of the same digest supersedes the earlier ones: publishing is approved while the latest
has not expired, so a shorter approval ends an earlier, longer one.

**Each check is published once, and an unknown outcome is looked up before posting again.** `ow publish-check`
renders the check again and requires an unexpired approval of exactly its digest. The repository must be on the
allowlist, so the token, limited to that repository's ID and `checks: write`, cannot reach another. The ledger records
the publication as dispatched before the request is sent. A `201` records it as published, with the check run's ID
and URL. If an earlier attempt was dispatched and never recorded as published, the publisher first lists the commit's
check runs named `OrderWitness` and records any whose `external_id` is the check digest. Only if none is found does it
post again. A published check is never posted again.

**A check stays on the commit it describes.** It is posted only on the verdict's revision. A later push or a
force-push does not move it, and nothing publishes a finding on another SHA.

## Alternatives considered

- **`success` or `failure` conclusions.** These would let an advisory tool gate merges. CI stays the only gate.
- **Approve with the review decision itself.** Accepting a finding and making it public are different acts. A
  separate approval with an expiry keeps an old acceptance from becoming a publication months later.
- **Post the bundle's whole report.** It is longer than a check needs, and its digest would bind more than is
  posted. The check carries the short verdict and the references needed to fetch and replay the evidence.
- **Rely on `external_id` alone for idempotency.** Without a ledger record before the request, a crash after GitHub
  created the run leaves no trace locally. With one, the reconciler knows to look before posting.
- **Publish automatically for allowlisted repositories.** The blueprint allows a preapproved per-repository policy.
  This ADR does not build one, so every publication needs an approval.

## Consequences

- The App needs Checks: read and write besides Actions: read, and the guide says so. Each token is still limited to
  one repository and the one permission its call needs.
- The ledger gains `approvals` and `publications` (schema 5). `ow backup` carries them like every other table.
- Tests use a stand-in GitHub. Posting a real check needs the owner's App installed on a repository they own.
