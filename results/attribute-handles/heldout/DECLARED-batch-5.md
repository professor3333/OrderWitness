Declared 2026-12-09T03:16:41Z, before any search, no-op check or arm ran on the fifth batch's incidents.

Procedure (as for the third and fourth batches): ranked and plain search, budget 24, then a three-trial witness of
each polluter found. Attribute handles would follow stage 2's procedure.

No attribute check runs for this batch:
- tokendito: its state is plain strings in tokendito.settings, but every handle in that module is refused by the
  credential-name policy, because the module name contains TOKEN (even attr:tokendito.settings:aws_region). The
  policy denies by substring, so this is a refusal by design, not a test of the adapter.
- anonapi (a factory_boy sequence counter), webssh (tornado's options object and a registry of worker objects) and
  fissa (a module rebound to another module) keep state no adapter can name.

Any result is published.
