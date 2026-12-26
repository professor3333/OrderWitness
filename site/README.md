# Evidence explorer

The page of the [evidence explorer](https://professor3333.github.io/OrderWitness/), the repository's homepage on
GitHub Pages ([ADR 0021](../docs/decisions/0021-evidence-explorer.md)). It lists every signed verdict, every job the
job loop ran, the screening ledger and the clean-machine reproductions.

| File | What it is |
|:--|:--|
| [`index.html`](index.html) | The page: an overview, then a view for each list. |
| [`app.js`](app.js) | Draws each view from `data/evidence.json`. It loads nothing from other hosts. |
| [`style.css`](style.css) | Light and dark themes, following the reader's setting. |
| [`favicon.svg`](favicon.svg) | The tab icon. |

## Building it

```bash
uv run python -m orderwitness.explorer --out _site
python3 -m http.server --directory _site 8000   # then open http://127.0.0.1:8000
```

The build copies these four files and two of the README's figures, and writes `data/evidence.json` and
`data/meta.json` from the committed results. It checks each verdict's signature against the published verifier key,
and fails on a verdict that no job of its run claimed. The data holds identifiers, outcomes and counts only: no
third-party source and no captured value.

The [`site` workflow](../.github/workflows/site.yml) builds it on every change to `main` that touches the results, the
page, its figures or the build, deploys it, and then checks that the live site serves the commit it built. A new job-loop run whose arms
have new names needs their labels in `ARM_TEXT` in `app.js`.
