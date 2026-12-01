# Public benchmark incidents

Incident manifests that are safe to publish: identifiers, orders, environments and target signatures, never project
source. Each manifest validates against `orderwitness.models.IncidentManifest`.

| Incident | Repository @ revision | Provenance | Split | Contamination |
|---|---|---|---|---|
| `parse_it-envvar.json` | `naorlivne/parse_it` @ `886d7de` | reconstructed | public demo | HIGH |

- **Provenance.** `reconstructed` means a curator built the order around a pair known from iPFlakies: unrelated
  tests sampled from the real collection, the polluter at a random position, the victim last
  (`orderwitness.curation.reconstruct_order`, recorded seed). It only qualifies after a clean replay of the
  whole order fails with the target signature (`ow confirm`).
- **Contamination.** Disclosed examples and historical public iPFlakies pairs are graded HIGH: their revisions and
  fixes predate many models. They are for demonstration and development, never blind evaluation.
- **Attribution.** The pair comes from the iPFlakies dataset by Wang, Chen and Lam
  ([doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)), licensed CC BY 4.0. The manifest is a
  derived work: the order is reconstructed and the target signature was measured here.
