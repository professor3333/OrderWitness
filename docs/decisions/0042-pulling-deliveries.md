# ADR 0042: Pull deliveries from the App's own log, so nothing listens

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0031](0031-webhook-intake.md), [ADR 0032](0032-webhook-listener.md),
  [ADR 0040](0040-delivery-worker.md)

## Context

A delivery reaches the ledger today only through `ow serve`, which listens on a loopback address, behind a public
HTTPS forwarder. On a laptop that forwarder is a third-party tunnel: it sees every payload, and the machine accepts
connections from the internet for as long as it runs. The milestone 6 demonstration used one
([record](../../results/github-app-demonstration/README.md)).

GitHub keeps an App's webhook deliveries for three days, whether or not they arrived, and an App can read them with
its own JWT ([#170](https://github.com/professor3333/OrderWitness/issues/170)):
- `GET /app/hook/deliveries` lists them, newest first, a page of at most 100, with a cursor in the `link` header. Each
  item has an `id` for the attempt, the `guid` that a redelivery keeps, the event, the installation and the status
  GitHub got.
- `GET /app/hook/deliveries/{id}` returns the request as sent: its headers and its payload, as parsed JSON rather than
  the raw body.

Three facts were checked on the real App before this decision. A delivery to an unreachable URL is logged with its
payload. The `guid` is the `X-GitHub-Delivery` header. Compact re-serialization of the parsed payload,
`json.dumps(payload, separators=(",", ":"))`, reproduces the signed bytes: the HMAC matched for all 12 deliveries in
the log on 2026-12-23, including 6 `workflow_run` payloads of about 21 KB.

## Decision

**`ow pull` reads the App's delivery log and gives each delivery not yet stored to the same intake function as the
listener.** `ow work --pull-secret` does the same at the start of each pass, so one worker takes a failed run from
GitHub's log to its job with nothing listening on the network.

- **Same judgment, same ledger.** The logged headers and the re-serialized payload go to `receive`, the function the
  listener and `ow intake` call (ADR 0031). The delivery ID is the same, so a ledger fed by the listener and by pulls
  keeps one answer per delivery, and a delivery stored by either is not fetched again.
- **The signature is checked, not assumed.** The payload is serialized compactly, first with non-ASCII characters
  escaped as JSON does by default, then without escaping. The bytes are used only if their HMAC under the webhook
  secret is the logged `X-Hub-Signature-256`. A payload that serializes back to neither is refused and not stored, as
  a bad signature is from the listener. Authenticity does not rest on the API call alone. That call is made over TLS
  to GitHub with the App's own key, but a delivery is accepted only as the bytes the secret signed.
- **What is fetched.** One detail call per new delivery ID, for its earliest attempt, oldest first. Pings and
  deliveries naming no installation are skipped, since intake never stores them. A delivery already stored is skipped
  by its installation and ID, before its detail is asked for.
- **Bounds.** At most 20 pages of 100 are listed. A detail answer is read up to 2 MiB, since the payload itself may be
  up to the listener's 1 MiB. Anything larger is refused.
- **Failures.** If GitHub cannot be reached or answers 5xx or 429, the pull stops with exit status 3. Deliveries
  stored so far stay stored, and the next pull goes on from the log. A refused call (4xx) stops it with exit
  status 1.
- **No new permission.** Reading the delivery log needs only the App's JWT, which `ow fetch` and `ow snapshot` already
  sign. No installation token is asked for.

## Alternatives considered

- **Trust the API call and skip the signature.** The call is authenticated, so this would work. But a ledger entry
  would then mean something different depending on how it arrived. Re-checking the HMAC keeps one meaning, and the
  three facts show that it costs nothing.
- **Store the payload as GitHub logged it and hash that.** Its digest would differ from a listener's for the same
  delivery, which ADR 0031 treats as a conflict.
- **Keep only the listener.** It answers in seconds, while a pull every N seconds answers in up to N. But it needs a
  public forwarder, which a single-machine install has no reason to run.

## Consequences

- A single machine can take deliveries with the webhook URL pointing anywhere, even an address that never answers.
  GitHub records each attempt as a failure, which is expected.
- A delivery not pulled within GitHub's three days is lost. `ow work --every N --pull-secret` with N well under that
  keeps up.
- Each pull costs one list call per 100 logged deliveries, plus one call per new delivery.
- If GitHub ever logs a payload that does not serialize back to its signed bytes, for example a float written in
  another form, that delivery is refused and reported. The listener stays the way to receive it.
