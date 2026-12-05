# ADR 0006: Evidence bundles are derived from the signed verdict and replayed offline

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

A signed verdict (ADR 0005) proves who accepted a claim, but a maintainer needs more before acting on it:
- something readable;
- a way to repeat the experiment on their own machine;
- a place to record whether they agree.

The product contract asks for an offline-replayable diagnosis bundle with JSON evidence, a review report in Markdown
and a declarative replay recipe, and for the owner's decision (accepted, rejected with a reason, or needs more
evidence) to be recorded without rewriting history.

## Decision

**`ow export` writes a bundle directory:**

| File | Content |
|:--|:--|
| `verdict.json` | the signed verdict, byte for byte as the verifier wrote it |
| `candidate.json` | the frozen claim |
| `verifier.pub` | the public key that checks the verdict |
| `report.md` | the reviewer's report, rendered deterministically from the verdict |
| `manifest.json` | format, schema version, each file's SHA-256 and size, a verdict summary, and the replay recipe |
| `reviews.jsonl` | owner decisions, appended later and not covered by the manifest |

**The signature is the only trust anchor.** The manifest is not signed. Instead, loading a bundle:
1. rejects an unsupported schema version with a message that names the supported one;
2. rejects unexpected files and symlinks;
3. checks every listed file against its digest;
4. checks the verdict's signature, against a pinned key if one is given;
5. re-derives the summary, the recipe and the report from the signed verdict and requires them to match.

An edited report, a doctored recipe or a swapped key therefore fails, even with its digest updated. Pinning a key
matters, because a bundle can carry any key. `ow replay` and `ow review` say so whenever no key is pinned.

**The replay recipe is declarative.** For each arm it states the expected result, every run's exact node order, and
each intervention's mode, handle and boundary. It also states the seed and the schedule that seed produces. The
schedule comes from the same function the verifier uses, `mechanism_schedule`, and verdicts must now list their
trials in exactly that order, so the recorded seed can be checked.

**`ow replay` is the maintainer's own check:**
- It confirms the project is the verdict's source tree. If not, it reports a project mismatch and runs nothing.
- It repeats all five arms in fresh containers, with the verdict's own seed unless another is given.
- **Reproduced** means the replay reached the same verdict. Per-arm results are shown side by side.
- A rebuilt image can be supplied with `--container`. The report then says the replay ran in a different image.
- Replays are never signed and never change the verdict.

**`ow review` appends decisions to `reviews.jsonl`:**
- Each entry is bound to the manifest digest and the candidate, with a contiguous sequence number.
- The latest entry is the decision in force. Nothing is rewritten.
- A rejection needs a reason.
- A log whose entries were reordered, or that reviews a different bundle, is refused.

## Consequences

- A maintainer can read, check, replay and decide on a finding without the model, the controller's state or network
  access, which the blueprint requires.
- **Replay needs the exact source tree.** The tree digest covers every file in the project directory. A git
  checkout, which carries a `.git` directory, will not match. The project must be exported the way its recipe
  describes.
- **Replay needs a compatible image.** The verifier's image ID is local to the machine that built it. Elsewhere, the
  image must be rebuilt from the recipe and passed with `--container`, and the report notes the difference.
  Hash-locked recipes make a rebuilt guest equivalent, but not bit-identical.
- **Reviews are not signed.** Anyone who can write to the bundle can append a decision. The log protects the order
  and the binding of decisions, not their authorship. Signed reviews would come with the GitHub integration's
  identities.
- **The bundle duplicates the verdict's content** in four files. They are small, and each one is checked against the
  signed original.

## Alternatives considered

- **Sign the whole bundle.** Rejected: the verifier would have to sign the report and recipe too, which ties
  presentation changes to the signing key. Deriving them from the signed verdict gives the same integrity.
- **A zip or tar archive.** Postponed: a plain directory is easy to read, diff and review in a pull request. An
  archive can wrap it later without changing the format.
- **Replay with a fresh seed by default.** Rejected as the default: reproducing the exact schedule is the clearer
  first check. `--seed` runs a different schedule when wanted.
- **Store reviews in the manifest.** Rejected: every decision would change the manifest's digest and invalidate the
  references earlier decisions make to it.
