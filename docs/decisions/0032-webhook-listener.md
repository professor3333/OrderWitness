# ADR 0032: The webhook listener: loopback only, one delivery at a time

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0031](0031-webhook-intake.md)

## Context

ADR 0031 judges a delivery given its headers and raw body, and stores the answer before giving it. Something has to
receive deliveries over HTTP and give GitHub the status code. The blueprint names the command,
`ow serve --bind 127.0.0.1`, and puts webhook intake on "a small authenticated host" in the trusted control plane.
Its threat model assumes reviewed repositories and accepts curated jobs only.

GitHub sends each delivery as one `POST` with a `Content-Length`, expects an answer within 10 seconds, and needs only
the status code. A listener reachable from the internet also hears from anyone else.

## Decision

**`ow serve` binds a loopback address only:** `127.0.0.1`, `::1` or `localhost`, and refuses any other. Exposing it is
the owner's choice of a forwarder: a tunnel or a reverse proxy that terminates TLS and forwards to it. Nothing in
OrderWitness opens a port to the network. A forwarder changes nothing about what is trusted, because every delivery
is judged by its signature, not by where it came from.

**It serves one path, `POST /webhook`, one request at a time.** Every other path is `404`, and every other method on
it `405`. One request at a time means one writer in the ledger, so two deliveries never race for the same run attempt,
and the database still enforces it if they did.

**The request is bounded before the body is read.** A missing or malformed `Content-Length` is `411`. One over 1 MiB is
`413`, and the body is not read. A connection that stalls is closed after 10 seconds. A request with the event,
delivery or signature header more than once is `400`, so no ambiguity reaches the judge.

**The response is the status code and nothing else.** GitHub shows the response in its delivery log, so the listener
returns an empty body and no server version, whatever the answer. The owner sees each answer on the listener's own
output: the delivery ID when stored, the answer, its code and the status. The secret and the body are never printed.

**The listener opens the ledger once and keeps it.** The secret file and the allowlist are read when it starts; a
change to either takes a restart.

## Alternatives considered

- **Binding any address, behind a flag.** One flag away from a port open to the internet with no TLS. A forwarder the
  owner runs does the same job and keeps the decision explicit.
- **A thread per request.** It would need a connection per thread and adds nothing at the rate a repository's CI fails.
- **An HTTP framework.** The standard library's server does all of the above; a framework would add a dependency to the
  trusted control plane for no feature intake needs.

## Consequences

- Deliveries can now arrive live, through a forwarder, and each is stored with its answer as ADR 0031 says.
- One slow client can hold the listener for up to 10 seconds. GitHub retries nothing by itself, but a redelivery from
  its log gets the stored answer.
- Creating the App, choosing a forwarder and pointing the App's webhook at it are the owner's steps, done once.
