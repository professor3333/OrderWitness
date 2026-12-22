# ADR 0031: Webhook intake: verify the raw body first, then store every signed delivery with its answer

- **Status:** Accepted
- **Date:** 2026-12-22
- **Amends:** [ADR 0012](0012-job-ledger.md) (the ledger's schema becomes version 3)

## Context

Milestone 6 connects OrderWitness to a repository through a GitHub App installation
([#151](https://github.com/professor3333/OrderWitness/issues/151)). The blueprint's contract for what arrives from
GitHub is short. Intake validates the HMAC on the raw payload, the event type, an installation allowlist and the SHA.
It deduplicates on the delivery ID, in a `deliveries(installation, delivery_id)` table of the ledger, and on a semantic
job key: repository, SHA, shard, incident hash and policy version. A 2xx response means durable intake only, and a
duplicate delivery gets back what was saved the first time. The threat model adds that fork events could otherwise
lead to publishing under the wrong identity, and that this release accepts curated jobs only.

A delivery arrives as headers and a body. `X-GitHub-Event` names the event, `X-GitHub-Delivery` is a GUID that a
redelivery keeps, and `X-Hub-Signature-256` is `sha256=` followed by the HMAC-SHA256 of the raw body under the App's
webhook secret. Anyone who can reach the listener can send any headers and body. Until the signature checks, nothing
in them is GitHub's word.

A failed CI run is reported by the `workflow_run` event, with action `completed` and conclusion `failure`. The event
names the run, its attempt, the commit it ran on and the repository its head came from. The incident itself, the
recorder's manifest, is an artifact of that run. Fetching it needs a token and the network, so it is a later step.

## Decision

**Intake is one function of the headers, the raw body, the secret, the allowlist and the time.** It answers each
delivery in one of four ways: `recorded`, `ignored`, `refused`, or a repeat of an earlier answer. A listener, a command
or a test calls it the same way. This ADR builds the function and a command for recorded deliveries; the HTTP listener,
fetching artifacts and publishing a check come later, each on top of it.

**Checks run in a fixed order, and the signature comes before parsing.**

1. A body over 1 MiB is refused. `workflow_run` deliveries are tens of kilobytes.
2. A missing event, delivery ID or signature header is refused, and so is an event name that is not lowercase letters
   and underscores, or a delivery ID that is not a GUID.
3. The signature is computed over the raw bytes and compared in constant time. A wrong or malformed one is refused.

Nothing refused at these steps is stored: anyone could have sent it, and storing it would let them fill the ledger.

4. Only now is the body parsed. A body that is not a JSON object is refused. `ping` is ignored here, because GitHub
   sends an App's ping without an installation. Any other body without an installation ID is refused.
5. The installation must be on the allowlist, and the repository must be the one repository the allowlist approves for
   it, matched by its numeric ID, which survives a rename.
6. `workflow_run` is handled as below. Any other event is refused, because an App subscribed only to `workflow_run`
   should never send one. A `workflow_run` body missing a field it needs is refused.
7. A `workflow_run` that is not `completed` with conclusion `failure` is ignored: no incident starts there.
8. A run whose head is in another repository, a fork, is refused, because its code has not been reviewed. A head SHA
   that is not 40 lowercase hexadecimal characters is refused too.
9. A run attempt already recorded by another delivery is ignored, and the answer names that delivery. This is the part
   of the semantic job key known at intake. The incident hash and the shard come with the manifest.
10. Otherwise the delivery is recorded: the installation, repository, SHA, workflow run and attempt, and the body's
    SHA-256.

**Every delivery that passes the signature and names an installation is stored with its answer, before the answer is
given,** whether that answer is `recorded`, `ignored` or `refused`. That makes the 2xx durable, and gives an audit of
every denial GitHub's signature vouches for. A delivery ID seen before gets its first answer back unchanged, and
nothing new is written. The same ID with a different body is refused as a conflict: GitHub's redeliveries keep the
body.

**Deliveries are a new ledger table, so the ledger's schema becomes version 3.** The table is keyed by installation and
delivery ID, as the blueprint says. Like the rest of the ledger it is append-only, and the database enforces it. A
version 2 ledger opens by having the table added, as version 1 did in ADR 0027, and `Ledger.read` reads a version 1 or
2 ledger as having no deliveries.

**The App is private**, so only the owner's account can install it. A public App could be installed by anyone, and each
of their signed deliveries would be stored as `not_allowed`.

**The secret and the allowlist are files the owner keeps outside the repository.** The secret file must be readable by
its owner alone, or intake refuses to start. The secret is never printed, logged or stored. The ledger keeps the body's
digest, never the body. The allowlist names each installation with its one repository, by numeric ID and full name.

**The answers map onto HTTP status codes for the listener:** `recorded` 202, `ignored` 200, and a refusal 400, 401,
403, 409 or 413 by its reason. A repeat gets its first answer's code. GitHub needs only the status code, so the
listener returns nothing else about a refusal.

## Alternatives considered

- **A separate intake database.** It would keep the job ledger's schema unchanged, but it would split the record a run
  is admitted from across two files, and the backup and restore of ADR 0028 would need to cover both. The blueprint's
  storage contract puts deliveries in the ledger.
- **Storing only recorded deliveries.** Simpler, but a refused delivery would then be judged again on every
  redelivery, perhaps against a changed allowlist, and there would be no audit of denials.
- **Parsing before checking the signature,** to refuse unknown events early. Parsing unauthenticated input buys
  nothing here, and an error in the parser would then face anyone on the network.
- **Accepting fork runs and filtering later.** The threat model names fork events as a way to publish under the wrong
  identity, and this release runs only reviewed code.

## Consequences

- A delivery can be checked offline and in tests with a throwaway secret, the way the listener will check it.
- Every ledger opened for writing by this build becomes version 3, and earlier builds refuse it, as with version 2.
- The semantic job key is complete only when the manifest is fetched. Until then, two attempts of one workflow run are
  two deliveries, as they should be, and the same attempt delivered twice is one.
- Nothing runs because of a delivery yet. Admitting a recorded delivery as a job needs the artifact, a token, and the
  build of the incident from it.

## Amendment, 2026-12-22: events GitHub sends unasked

The first real App, subscribed only to `workflow_run`, also received `installation` (`created`) when it was installed
and `check_suite` (`requested`) on every push, the second because it holds the Checks permission. This decision had
answered any event other than `workflow_run` with 400, so GitHub listed each of them as a failed delivery, and an
`installation` event, which names no single repository, was judged malformed.

A signed delivery of an allowlisted installation for any event other than `workflow_run` is now **ignored** (200) and
stored, and it is judged before the repository is read. The code keeps its name, `unsupported_event`, so a ledger that
holds it still opens in 0.6.0; only the status changes, so a redelivery of one stored earlier is now answered 200. A
delivery from an installation not on the allowlist is still refused (403), and an unsigned one is still never read.
