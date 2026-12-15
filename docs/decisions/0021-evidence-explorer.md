# ADR 0021: A static evidence explorer on GitHub Pages

- **Status:** Accepted
- **Date:** 2026-12-15

## Context

The project's evidence is spread over many folders under `results/`:
- 35 signed verdicts in six folders;
- 129 jobs in five job-loop runs;
- a screening ledger of 70 repositories;
- eight reproduction records.

A reader who wants to know whether a claim was signed, which job made it, or what happened to a screened repository
has to open several JSON files and know how they connect. The README can show headline numbers, but not every row.

The blueprint plans no hosted service: the controller, worker and verifier run on one machine, and evidence is
published as committed results and release assets. A web page that serves those same committed files, and nothing
else, adds no service and no new trust: it is another view of what is already public.

## Decision

**A static page on GitHub Pages lists every published record, built from `results/` by `orderwitness.explorer`.**
- The page is three files in `site/`: HTML, a script and a stylesheet. The builder adds one JSON file of rows.
- It lists:
  - every signed verdict, with its arms, seed and run;
  - every job, with its claim, its cost and the verdict signed for that claim, if any;
  - the screening ledger;
  - the reproduction records.

  Each row links to the committed file it came from.
- **The builder checks every verdict's signature** against the published verifier key and the verdict's own
  candidate, and fails the build rather than publish a verdict that does not check. The page can't show a verdict
  that `ow check` would reject.
- **It holds identifiers, outcomes and counts only,** exactly as the results do: no third-party source, and no
  captured value.
- **It loads nothing from other hosts.** A content security policy allows scripts, styles, images and data from the
  page's own origin only. The script builds the page from DOM calls and never as HTML, so no record can inject
  markup.

**The `site` workflow publishes it from `main`, with no secret.** It runs when `main` changes the results, the page or
its builder, or by hand.
- The build job is read-only.
- Only the deploy job gets `pages: write` and `id-token: write`, which the Pages deployment needs.
- A last job checks the live site: it waits until the site serves the commit just built, then checks that every
  verdict is listed.

## Consequences

- A reader can browse every published record and follow it to its file, without cloning the repository.
- The page shows the results as committed on `main`. It can't run anything, and it can't accept a claim.
- A change to the results updates the page on the next push. A record that fails its signature check stops the
  deployment, and the previous page stays live.
- A unit test builds the site from the real results on every commit. It checks that the site:
  - lists every record;
  - shows every supported verdict with all 15 expected outcomes;
  - attaches each job to its own signed verdict;
  - links only to committed files;
  - loads nothing from another host.
- Every workflow, this one included, pins its actions to commits, starts read-only and reads no secret. A unit test
  now checks all three for every workflow file.
