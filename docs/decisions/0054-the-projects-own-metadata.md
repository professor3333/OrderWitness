# ADR 0054: An incident names the project's own installed packages

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

Some projects look themselves up at import, for example `pkg_resources.get_distribution("h5nav").version` or pbr's
`VersionInfo`. That works only for an installed package. The guest never installs the project: its image is built from
a lock of the dependencies, and the checkout is mounted read-only. So nothing could be collected at screening positions
72 (h5nav) and 127 (instabrade), and a run captured from such a project's own CI could not be replayed.

## Decision

**An incident may name the project's own packages, each as `NAME==VERSION`, and every replay shows them as
installed.** The runner writes a `.dist-info` folder for each beside the recorder, on the import path. It holds a name
and a version, and nothing else: no files, requirements or entry points.

**The recorder finds them in a recorded run.** A package counts as the project's own when its installer noted, in
`direct_url.json`, that it came from a directory of the project, or when an older editable install left an `.egg-info`
folder in the checkout. `ow capture` copies the list into the incident. Every other package belongs to the image.

**A curator states them** with `--installed NAME==VERSION` on `ow collect`, `ow-curate draft` and `ow-curate control`.

## Consequences

- Code that asks for its own name or version works in a replay, through `importlib.metadata`, `pkg_resources` and pbr.
- The folder comes first on the import path, so a declared package hides one of the same name in the image.
- **A pytest plugin that the project registers through its own entry point is still not loaded.** Nor do lookups of the
  project's own requirements, files or console scripts work. Entry points name code that a replay would then run, and
  no screened project was blocked by this, so it needs its own decision.
- An incident without such packages is written as before, so every published digest stays valid.
- Capturing this needs the recorder of the release after 0.14.0. Screening outcomes stay as recorded.
  The [repeated attempts](../../results/own-metadata/README.md) are a secondary analysis.

## Alternatives considered

- **Install the project in the image.** Rejected. The image would hold project source, would need a build for every
  revision, and would run the project's own build code. A second copy of the package could also be imported in place
  of the mounted checkout.
- **Copy the whole `.dist-info` folder from the recorded run.** Rejected. The stream would carry free text from the
  project, and the entry points described above.
- **Read the version from `setup.py`.** Rejected. That means running it, and versions often come from git tags.
