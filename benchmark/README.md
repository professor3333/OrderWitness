# Benchmark

The incidents OrderWitness is measured on, as manifests: identifiers, the captured order, the environment and the
target signature, never project source. Each validates against `orderwitness.models.IncidentManifest`. The
[dataset card](../docs/dataset_card.md) says where they come from and how they were screened.

- [`public/`](public/README.md): every incident manifest that is safe to publish, with its provenance, split and
  contamination grade.
- [`locked/`](locked/README.md): the locked evaluation set, version 1, of 24 positives and 12 negative controls that
  no policy has run on ([ADR 0023](../docs/decisions/0023-locked-evaluation-set.md)). No policy may run on it before
  its run is declared and pushed.
