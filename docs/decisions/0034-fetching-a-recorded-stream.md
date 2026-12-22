# ADR 0034: Fetching a recorded run's stream with the App

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0031](0031-webhook-intake.md), [ADR 0033](0033-captured-incidents.md)

## Context

Intake stores each failed `workflow_run` it accepted: the installation, the repository's ID, the run, its attempt
and the head commit (ADR 0031). `ow capture` turns a recorder stream into an incident when it is given the repository
and commit (ADR 0033), and the guide has the project's CI keep that stream as an artifact named
`orderwitness-events`. What is missing is getting that artifact for a stored delivery.

GitHub's documentation (read 2026-12-22) gives the path. An App signs a JWT with RS256, issued by its client ID,
with `iat` 60 seconds in the past and `exp` at most 10 minutes ahead. It exchanges that at
`POST /app/installations/{id}/access_tokens` for an installation token that lasts an hour, and can limit the token to
listed repository IDs and to `actions: read`. `GET /repos/{owner}/{repo}/actions/runs/{run_id}/artifacts?name=...`
lists a run's artifacts, each with `size_in_bytes`, `expired` and a `workflow_run` holding `id`, `repository_id` and
`head_sha`. `GET .../actions/artifacts/{id}/zip` answers `302` with a `Location` that expires after a minute.
Installation tokens are no longer guaranteed to be 40 characters long.

The blueprint asks for `actions:read` "only if fetching artifacts", no other permission for this, and provider and
GitHub credentials kept in the control plane.

## Decision

**`ow fetch` captures the stream of every recorded delivery that has none yet, one at a time,** and stores the
outcome in the ledger before it moves on. A delivery's capture is recorded once; fetching again skips it.

**The App's key stays on the owner's machine and its token stays in memory.** The key file must be readable by its
owner only, like the webhook secret. Each fetch signs a fresh JWT, which lives 9 minutes, and asks for a token limited
to the delivery's one repository ID and `actions: read`; the token is never stored, printed or logged, and nothing
assumes its length.

**Every response is checked against the delivery before it is used.** The repository's name in the request path comes
from the allowlist, but the run must be the delivery's run: exactly one artifact named `orderwitness-events`, not
expired, whose `workflow_run` has the delivery's run ID, repository ID and head commit. Anything else is recorded as a
refusal with its reason.

**Downloads are bounded and never followed with credentials.** The artifact must declare at most 32 MiB. The `302` is
not followed automatically: its `Location` must be `https`, and it is fetched without the `Authorization` header. The
body is read up to 32 MiB plus the archive's overhead and opened in memory, never extracted to disk. It must hold
exactly one file, `ow-events.jsonl`, whose declared and actual sizes are at most 32 MiB.

**The capture uses the delivery's identity.** The stream goes to ADR 0033's capture with the repository URL built from
the allowlist's name and the commit from the stored delivery. The stream and any incident are kept beside the ledger,
named by their SHA-256, and the ledger records the delivery, the codes, the reason and both digests.

| Code | When |
|:--|:--|
| `captured` | The stream gave an incident |
| any ADR 0033 code | The stream was fetched but gave no incident |
| `no_artifact` | The run has no unexpired `orderwitness-events` artifact |
| `ambiguous` | The run has more than one |
| `wrong_run` | The artifact's run, repository or commit is not the delivery's |
| `too_large` | The artifact declares, or its download or file holds, more than the bound |
| `bad_archive` | Not a zip holding exactly `ow-events.jsonl` |
| `refused` | GitHub refused the token or a request (401, 403, 404, 410), with the status |

A transport failure (no connection, a timeout, a 5xx or a 429) records nothing, so a later `ow fetch` tries that
delivery again. A delivery whose installation the allowlist no longer approves for its repository is skipped, and
nothing is recorded or asked of GitHub for it.

## Alternatives considered

- **Fetch inside the listener.** The listener answers GitHub within its timeout and holds no outbound credentials. A
  separate command keeps the App key out of the process that faces the network.
- **Store the installation token.** It would outlive the fetch that needed it. A fresh one per delivery costs one
  request.
- **Follow redirects with urllib.** Its redirect handler keeps request headers, so the token would reach the storage
  host.
- **Use the repository name from the stream or payload.** Neither is signed into the stored delivery; the allowlist is
  the owner's own statement, and the IDs in each response are checked against the delivery.

## Consequences

- The App needs Actions read and nothing else; the guide adds its private key and client ID.
- A captured incident still needs a recipe and an approved image before `ow confirm`.
- Tests use a stand-in transport and a throwaway RSA key; no test reaches GitHub.
