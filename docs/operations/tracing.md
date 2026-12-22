# Tracing a job

`ow investigate --trace PATH` and `ow-verifier verify --trace PATH` append the command's OpenTelemetry spans to a local
file ([ADR 0038](../decisions/0038-traces.md)). The ledger says what a job paid for. A trace says where its time
went: building context, asking the model, validating the reply, each replay, and each of the verifier's trials.

```bash
uv run ow investigate --project workspaces/parse_it --container orderwitness-guest:parse_it-886d7de \
  --incident benchmark/public/parse_it-envvar.json --ledger runs/parse_it.db --trace runs/traces.jsonl
uv run ow traces runs/traces.jsonl
```

`ow traces` prints a line per span name with its count, its errors, and its p50 and p95 durations by nearest rank. It
then gives the run's phase changes and three tallies:
- decisions: paid, answered from the record, or refused;
- tool calls: repeated, or not dispatched;
- replays: paid, or answered from the record.

A replay span covers the whole replay, including starting the container. The replay time it carries (`ow.wall_ms`) is
the guest's own, so the gap between the two is the container's start-up.

## What a span holds

| Span | Inside | Attributes |
|---|---|---|
| `ow.job` | | run ID, job key, task hash, policy hash and version, model ID, prompt digests, image ID, tree digest, strategy, role, whether code is read, replayed or resumed; at the end, how it ended, why it stopped, the claim level and the step count |
| `ow.decision` | `ow.job` | the step it decides |
| `ow.context_pack` | `ow.decision` | message count, prompt bytes |
| `ow.model_request` | `ow.decision` | attempt key, outcome, input and output tokens, whether the reply came from the record |
| `ow.validation` | `ow.decision` | the action, or the refusal code |
| `ow.tool` | `ow.job` | step, actor, action, whether it was dispatched, its code, the step it repeats |
| `ow.replay` | `ow.tool` | attempt key, test count, whether it restores or observes, whether it came from the record, replay time |
| `ow.verify` | | candidate digest, verdict, stale reason count, verifier key ID |
| `ow.verification` | `ow.verify`, or a job's command | seed, trial count, verdict |
| `ow.trial` | `ow.verification` | index, arm, outcome, replay time |

Phase changes are `ow.transition` events, with the phases before and after. The service name is
`orderwitness-controller` or `orderwitness-verifier`.

A span holds no node ID, handle name, prompt or reply text, source, state value or guest output. Tests appear as
integer handles, and state as `H<n>`. Read a trace beside the job's report, which names everything. An exception is
kept by its class name alone. The exporter writes only allowlisted attribute keys and counts any others in
`ow.dropped_attributes`.

## The file

Each line is one OTLP/JSON export request: the format of the OpenTelemetry Collector's file exporter. To look at a
trace in another tool, point a collector's `otlpjsonfile` receiver at the file and export from the collector. Nothing
in OrderWitness sends spans anywhere: there is no network exporter, and the `OTEL_*` environment variables do not
change what is written.

The file is created readable by its owner only, and appended to, so several commands may share it, each as its own
trace. A command that dies keeps every span that ended before it. `ow traces` counts a line cut short and leaves it
out. Traces are working files: they are not published with results, and nothing deletes them for you.
