# ADR 0038: Traces of a job and its verification

- **Status:** Accepted
- **Date:** 2026-12-22
- **Builds on:** [ADR 0005](0005-independent-signing-verifier.md), [ADR 0012](0012-job-ledger.md),
  [ADR 0016](0016-job-loop.md)

## Context

The ledger records what a job paid for: each replay, model decision and read, with its reservation and its receipt.
It does not record where a job's time went between those attempts, such as how long a context pack took to build, a
reply to validate, or the verifier to run one arm. Nor does it let the verifier's trials be read as one timeline
beside the job that proposed them. The blueprint's operations section asks for child spans for the task, context
pack, model request, validation, tool dispatch, observation, transition, verifier arm and review. Each span should
carry the run ID and the versions of the policy, model, prompt, tool and image, with timings and resource counts. Only
bounded, redacted evidence hashes go in, never raw sensitive values. The spans go to a local JSONL file through the
OpenTelemetry Python SDK.

Milestone 6 lists tracing beside intake, the check and backups.

## Decision

**`ow investigate --trace PATH` and `ow-verifier verify --trace PATH` write OpenTelemetry spans to a local file.**
Without the option nothing is traced. The instrumented code calls the OpenTelemetry API, and the API does nothing until
a command installs a tracer. The command installs its own tracer provider for the length of the command and shuts it
down at the end. It never installs the process-wide provider, so a test or a second command in the same process starts
clean. There is no network exporter, and none is installed: the only exporter writes to the file.

**The file holds OTLP/JSON, one export request per line.** This is the format of the OpenTelemetry Collector's file
exporter, and the collector's `otlpjsonfile` receiver reads it. So a trace can be loaded into any OpenTelemetry tool
without a converter. IDs are hex, 64-bit integers are decimal strings, and every span is internal. Each span is written
as it ends, by a synchronous processor, so a job that dies keeps every span that finished before it. The file is opened
for appending, with mode 0600 when it is created. Several commands may write one file, and each command is its own
trace.

**The spans:**

| Span | Where | Says |
|---|---|---|
| `ow.job` | `ow investigate` | run ID, job key, task hash, policy hash and version, model ID, both prompt digests, image ID, tree digest, strategy, role, whether code is read, replayed or resumed; at the end, how the job ended, why it stopped, its claim level and its step count |
| `ow.decision` | each model decision | the step it decides |
| `ow.context_pack` | inside a decision | message count and prompt bytes |
| `ow.model_request` | inside a decision | attempt key, outcome, input and output tokens, whether the reply came from the record |
| `ow.validation` | inside a decision | the action named, or the refusal code |
| `ow.tool` | each action dispatched | step, actor, action, whether it was dispatched, its code, and the step it repeats if any |
| `ow.replay` | each probe the ledger meters | attempt key, test count, whether it restores or observes, whether it came from the record, replay time |
| `ow.verification` | the five-arm check, in either identity | seed, trial count, verdict |
| `ow.trial` | each arm trial | index, arm, outcome, replay time |
| `ow.verify` | `ow-verifier verify` | candidate digest, verdict, stale reasons count, verifier key ID |

A run's phase changes are events on the span that is current when the ledger advances it, named `ow.transition`, with
the phases before and after. The service name tells the identities apart: `orderwitness-controller` or
`orderwitness-verifier`.

**Spans carry identifiers, digests, codes, counts and timings, never project content.** A span carries no node ID, no
handle name, no prompt or reply text, no source span, no state value and no guest output. Tests are named by their
integer handles, and state by `H<n>`. The ledger's keys and the run ID tie a span to its attempt. The exporter writes
only the attribute keys on a fixed allowlist, with strings cut to 128 characters, and it counts the attributes it drops
in `ow.dropped_attributes`. The tests require a traced job to drop none, so the allowlist and the instrumentation stay
in step.

**An exception is recorded by its type alone.** OpenTelemetry's default records an exception's message and stack trace
as an event, and its message as the span's status. Here a message can hold guest stderr or a host path. Every span is
opened through one helper that turns both off, and an exception sets the status to error with only the exception's
class name. The exporter writes a status description only when it looks like a class name.

**The SDK's settings come from the command, not the environment.** The resource holds only the service name and
version, without the SDK's environment detectors, so `OTEL_RESOURCE_ATTRIBUTES` cannot add to it. The sampler is
always on, and the span limits are set in code.

**`ow traces PATH` summarizes a trace file.** It gives each span name's count with its p50 and p95 duration, and the
transitions. It also counts refused decisions, repeated tool calls and replays answered from the record. This is the
first part of the blueprint's daily operating report.

**Tracing changes nothing a job does.** A span only reads values the job already has, and the job's digests, steps and
ledger records are the same with or without `--trace`. A test runs the same scripted job both ways and compares
them.

## Alternatives considered

- **Derive spans from the ledger after the fact.** The ledger has every attempt's reservation and commit times, so an
  exporter could rebuild replay and decision spans with no new dependency. It cannot see time spent outside an
  attempt, such as packing, validating or the verifier's trials. Its timestamps also mark ledger transactions, not the
  work between them. The ledger remains the authority on spend. Traces add the timeline.
- **A hand-written tracer with our own JSON.** It would avoid two dependencies, but nothing else could read the file,
  and context propagation, span IDs and limits would be ours to get right. The OpenTelemetry API and SDK are Apache-2.0
  and pinned in the lock, with one further dependency (semantic conventions), and the blueprint names them.
- **The global tracer provider, configured from the environment.** This is OpenTelemetry's usual setup. A process can
  set the global provider only once, so a test suite, or a command that runs two jobs, could not trace each one. The
  environment would also decide what a trace contains, and here the code should.
- **Node IDs and handle names in spans.** They would make a trace readable on its own. They are identifiers, not
  values, but a trace is a working file that is easy to attach to an issue. With opaque handles, a trace can be shared
  without first checking it. A trace is read beside the job report, which names everything.
- **An OTLP exporter to a collector.** Nothing in this release runs a collector, and an exporter that sends spans over
  the network is a path for source-derived data to leave the machine. The file format lets a collector read the file
  if one is ever run.

## Consequences

- Two runtime dependencies, `opentelemetry-api` and `opentelemetry-sdk`, plus `opentelemetry-semantic-conventions`.
  Only the controller and the verifier import them. The in-guest recorder never does, and guests never see them.
- Traces are local working files. They are not published as results, and the user deletes them. They hold no project
  content, but they do hold run IDs, digests and timings.
- `ow review` is not traced. A review is one record, and the record is its own account.
- Resource counts are limited to tokens and replay times. Process CPU time inside a guest isn't visible to the
  controller.
