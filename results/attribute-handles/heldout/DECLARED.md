Declared 2026-12-08T03:04:15Z, before any no-op check or arm ran on these incidents.

Procedure (same as ADR 0011 stage 2): no-op check, 3 trials per check; then ow verify, seed 301, 5 arms x 3 trials,
on the recipe image, with the polluter the incident was drafted with.

| Incident | Handle | Why this handle | Expectation |
|---|---|---|---|
| terrascan-failures | attr:terrascan.terrascan:jsonOutput | module dict whose failures list the polluter fills | open |
| pyMeterBus-debug | attr:meterbus.globals:g.debug | class flag the polluter sets True | open |
| epsagon-python-disable | env:DISABLE_EPSAGON_PATCH | the only state the polluter changes that an adapter can name; the victim calls rebound functions | order witness only (not the cause) |
| coinbase-commerce-python-resource-map | attr:coinbase_commerce.util:RESOURCE_MAP | registry of classes, not JSON data | arms invalid (fail closed), so no mechanism |

No handle is changed after results are seen. Any result is published.
