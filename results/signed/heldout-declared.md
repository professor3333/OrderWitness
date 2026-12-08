Declared 2026-12-08T03:47:37Z, before any candidate was frozen or verified.

| Incident | Role | Handle | Why | Expected verdict |
|---|---|---|---|---|
| terrascan-failures | claim | attr:terrascan.terrascan:jsonOutput | supported in the held-out controller-side check | mechanism_supported |
| terrascan-failures | control | attr:terrascan.terrascan:Rules.rules | the polluter also appends rule names to it, but the exit code depends only on jsonOutput | order_witness_only |
| pyMeterBus-debug | claim | attr:meterbus.globals:g.debug | supported in the held-out controller-side check | mechanism_supported |
| pyMeterBus-debug | control | attr:meterbus.globals:g._field_defaults | a sibling attribute on the same class, an empty dict nothing touches | order_witness_only |

Seeds are chosen by the verifier. Any verdict is published.
