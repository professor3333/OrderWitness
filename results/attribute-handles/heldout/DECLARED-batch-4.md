Declared 2026-12-08T10:40:44Z, before any search, no-op check or arm ran on the fourth batch's incidents.

Procedure (as for the third batch): ranked and plain search, budget 24, then a three-trial witness of each polluter
found. For attribute handles: a no-op check, 3 trials per condition, then ow verify, seed 301, 5 arms x 3 trials, on
the recipe image, with the polluter the incident was drafted with.

| Incident | Handle | Why | Expectation |
|---|---|---|---|
| crom-auto-id | attr:cromulent.model:factory.auto_id_type | a string on the module-level factory instance that the polluter sets to "broken" | open |
| crom-auto-id | attr:cromulent.model:factory.auto_assign_id | the polluter assigns it too, but to True, the value it already has | order witness only |

Not checked, because no adapter can name the state: metcli (a module function replaced by a mock), logx (a logging
handler's formatter), sqs-polling (a cached client, here a mock).

No handle is changed after results are seen. Any result is published.
