# Contributing to OrderWitness

Thank you for helping. OrderWitness runs other projects' test suites, so its trust model shapes how changes are made:
read the [security policy](SECURITY.md) first. Only reviewed repositories are in scope, and a report is something a
maintainer replays, not a verdict to act on unread.

## How to help

OrderWitness has one author, who wrote every commit in its history. That keeps one accountable person behind each
published result and each signed verdict, so **pull requests from outside the project are not merged.** Issues are
the way in, and they are welcome:

- **A bug,** with the command, the incident or fixture, and what you expected
  ([bug report](https://github.com/professor3333/OrderWitness/issues/new?template=bug_report.yml)).
- **A result that does not reproduce** for you, or a repository that reproduces differently: the screening ledger,
  the recipes and the signed verdicts are all meant to be checked
  ([a published result looks wrong](https://github.com/professor3333/OrderWitness/issues/new?template=wrong_result.yml)).
- **A change you would like,** with the reason
  ([feature request](https://github.com/professor3333/OrderWitness/issues/new?template=feature_request.yml)).
- **A security problem:** report it privately, as the [security policy](SECURITY.md) says, never in an issue.

When an issue leads to a change, the maintainer writes it, and the changelog entry credits the issue and its author.
A pull request opened anyway is closed with thanks, and treated like an issue: the idea is credited the same way, and
its code is not copied.

## Setting up

You need [uv](https://docs.astral.sh/uv/), Python 3.12 and, for the container tests, a Docker-compatible engine.

```bash
uv sync                    # the locked development environment
uv run ruff check          # lint
uv run ruff format         # format
uv run mypy                # strict type-check, of src, tests and the figure scripts
uv run pytest              # the suite; container tests skip when no engine is running
```

CI runs the same checks and also requires a container engine, so the container tests never silently skip there. The
integration suites run again under Python 3.8 guests:
`OW_GUEST_PYTHON=/path/to/python3.8 uv run pytest tests/integration -m "not container"`. Tests need no network, no
API keys and no model weights.

## How changes are made

These are the maintainer's rules, written down so that a reader can check the history against them.

- **Start from an issue** for anything beyond a small fix, so the approach can be agreed first.
- **Branch from `main`** as `feature/<name>`, `fix/<name>` or `docs/<name>`, and open one pull request per change.
- **Commit in small steps** that each build and pass the checks, with [Conventional Commits](https://www.conventionalcommits.org/)
  messages: `feat:`, `fix:`, `test:`, `docs:`, `build:`, `ci:`, `refactor:` or `chore:`, with an optional scope
  such as `feat(controller):`. The body says what changed and why.
- **Add the change to [`CHANGELOG.md`](CHANGELOG.md)** under Unreleased, in the section it belongs to.
- **Write an ADR** in [`docs/decisions/`](docs/decisions/) when a change makes or reverses a design decision, and
  list it in the area it belongs to in the [index](docs/decisions/README.md); a test fails until it is there.
- **Never edit a prompt version** that a published run used. Add the next version beside it.
- **Cite tests by node ID** when a document says that something is covered: the test file's path and the test's name
  joined by `::`, or `…::` and the name for the file named just before. `tests/unit/test_docs.py` checks that every
  cited test exists and that every relative link resolves to a committed file or heading.

`main` is protected: the `ci` check must pass on a branch that is up to date with `main`. The maintainer merges by
fast-forwarding `main` to the reviewed branch, so history stays linear and every commit keeps its author.

## Evidence and results

Results are the product, so they follow stricter rules than code:

- **Label every claim:** `[ACTUAL RESULT]` for a measurement made here, `[ESTIMATED]` for one with stated
  assumptions, `[PROPOSED]` for a design not yet built. Say whether a result is on development or held-out
  incidents.
- **Never write a number that was not measured,** not even as a placeholder. Every timeout, abstention and partial
  finding stays in the denominator.
- **Do not tune anything on held-out incidents.** They are used once, after the change is frozen.
- **Verdicts are signed only by the independent verifier,** on the maintainer's machine, never in CI.

## What may be committed

- Our own code, tests, fixture projects, prompts, recipes, locks, manifests, receipts and redacted results.
- **Never** third-party source, test logs, container images or model weights. Record identifiers instead: repository
  URLs, revisions, node IDs, paths, line ranges and digests. Each upstream project's license at its revision belongs
  in its recipe and in [`ATTRIBUTION.md`](ATTRIBUTION.md).
- **Never** secrets or keys, and no local paths or account names in committed files or lock headers (pass
  `--no-header` to `uv pip compile`).

## Releases

Versions follow Semantic Versioning; a 0.x version says the interface can still change. A release's version appears in
`pyproject.toml`, `uv.lock`, `CITATION.cff`, the changelog and the README's install command, and unit tests fail until
they agree. How a release is made, and what it
carries, is in the README's [Development](README.md#development) section, under Releases and
[ADR 0018](docs/decisions/0018-versions-and-releases.md).

## License

The project is licensed under [Apache-2.0](LICENSE). Text you post in an issue stays yours; a change it leads to is
written for the project and licensed with it.
