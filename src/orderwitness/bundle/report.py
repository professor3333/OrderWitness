"""The reviewer's report: a Markdown rendering of a signed verdict.

Rendering is deterministic, so a bundle can prove its report was not edited by
rendering it again from the signed verdict and comparing bytes.
"""

from __future__ import annotations

from typing import Final

from orderwitness.models.enums import ProbeResult, Verdict
from orderwitness.models.handle import StateHandle, placebo_for
from orderwitness.probe.mechanism import EXPECTED, MechanismReport
from orderwitness.probe.witness import Recipe
from orderwitness.verifier.manifest import SignedVerdict, VerdictStatement

REPORT_FILE: Final = "report.md"

_ARM_RUNS = {
    Recipe.ALONE: "victim alone",
    Recipe.PAIR: "polluter, then victim",
    Recipe.RESTORE: "polluter, restore the handle before the victim",
    Recipe.SHAM: "polluter, restore the untouched placebo `{placebo}` before the victim",
    Recipe.TRANSFER: (
        "fresh donor polluter captures the handle; a clean victim gets only that value"
    ),
}

_MEANING = {
    Verdict.MECHANISM_SUPPORTED: (
        "The victim passes alone and fails after the polluter. Restoring **{handle}** before the "
        "victim rescued it in every trial, a sham restore of an untouched key did not, and "
        "transferring only that value into a clean victim reproduced the failure. The handle is "
        "sufficient to explain this failure. Other shared state may be sufficient too. This "
        "supports triage; it is not a guarantee about any fix."
    ),
    Verdict.ORDER_WITNESS_ONLY: (
        "The victim passes alone and fails after the polluter, so the pair is a reproducible "
        "order witness. The mechanism arms did not all hold for **{handle}**, so that handle does "
        "not explain the failure and **the cause is left empty**. The polluter may change other "
        "state, or need more than one channel."
    ),
    Verdict.INCONCLUSIVE: (
        "Running the polluter before the victim did not separate cleanly from running the victim "
        "alone, so no order witness was established and nothing is claimed about **{handle}**."
    ),
    Verdict.STALE: (
        "The project did not match the frozen candidate, so the verifier ran no trials. Freeze a "
        "new candidate from the current source to verify it."
    ),
}


def render_report(signed: SignedVerdict, *, bundle_name: str = "BUNDLE") -> str:
    statement = signed.statement
    candidate = statement.candidate
    incident = candidate.incident
    target = incident.signature
    title = statement.verdict.value.replace("_", " ")
    lines = [
        "# OrderWitness evidence report",
        "",
        f"**Verdict: {title}.** Signed by the independent verifier, key "
        f"`{statement.verifier.key_id[:16]}`, at {statement.issued_at}.",
        "",
        "## Claim",
        "",
        "| | |",
        "|:--|:--|",
        f"| Repository | {incident.repository} @ `{incident.revision}` |",
        f"| Polluter | `{candidate.polluter}` |",
        f"| Victim | `{incident.victim}` |",
        f"| State handle | `{candidate.handle}` |",
        f"| Target failure | {target.phase.value} phase · `{target.exception_type}` · "
        f"`{target.location}` |",
        f"| Candidate digest | `{statement.candidate_digest}` |",
        "",
        "## What this means",
        "",
        meaning(statement.verdict, candidate.handle),
        "",
    ]
    if statement.report is not None:
        lines += _evidence(statement.report, candidate.handle)
    for reason in statement.stale_reasons:
        lines += [f"- Stale: {reason.value.replace('_', ' ')}.", ""]
    lines += _environment(statement)
    lines += _instructions(statement, bundle_name)
    return "\n".join(lines).rstrip() + "\n"


def meaning(verdict: Verdict, handle: StateHandle) -> str:
    """What an issued verdict says about the handle, in the report's words."""
    return _MEANING[verdict].format(handle=f"`{handle}`")


def arm_counts(
    report: MechanismReport,
) -> list[tuple[Recipe, ProbeResult, int, int, list[str]]]:
    """Each arm's expected result, how many trials gave it, of how many, and what else came."""
    counts = []
    for recipe, expected in EXPECTED.items():
        results = report.results(recipe)
        matching = sum(result is expected for result in results)
        others = sorted({r.value for r in results if r is not expected})
        counts.append((recipe, expected, matching, len(results), others))
    return counts


def _evidence(report: MechanismReport, handle: StateHandle) -> list[str]:
    lines = [
        "## Evidence",
        "",
        f"Five arms, {report.trials_per_arm} fresh trials each, run in a schedule the verifier "
        f"chose (seed {report.seed}). Every trial ran in a new container.",
        "",
        "| Arm | What runs | Expected | Observed |",
        "|:--|:--|:--|:--|",
    ]
    for recipe, expected, matching, total, others in arm_counts(report):
        detail = f" (other: {', '.join(others)})" if others else ""
        lines.append(
            f"| {recipe.value} | {_ARM_RUNS[recipe].format(placebo=placebo_for(handle))} | "
            f"`{expected.value}` | "
            f"{matching}/{total}{detail} |"
        )
    dissent = [t for t in report.trials if t.observation.result is not EXPECTED[t.recipe]]
    lines += ["", "### Observations that disagree with the claim", ""]
    if not dissent:
        lines.append("None: every trial gave its arm's expected result.")
    for trial in sorted(dissent, key=lambda t: t.index):
        reason = f", reason `{trial.observation.reason.value}`" if trial.observation.reason else ""
        lines.append(
            f"- Trial {trial.index} · {trial.recipe.value}: `{trial.observation.result.value}` "
            f"(expected `{EXPECTED[trial.recipe].value}`{reason})"
        )
    return [*lines, ""]


def _environment(statement: VerdictStatement) -> list[str]:
    candidate = statement.candidate
    runner = candidate.incident.runner
    plugins = ", ".join(f"`{p}`" for p in runner.disabled_plugins) or "none"
    variables = ", ".join(f"`{name}`" for name in sorted(runner.environment)) or "none"
    return [
        "## Environment",
        "",
        f"- Source tree digest: `{candidate.project_tree}`",
        f"- Guest image: `{candidate.image}`",
        f"- Python {runner.python_version}, pytest {runner.pytest_version}, "
        f"hash seed `{runner.hash_seed or '0'}`",
        f"- Disabled plugins: {plugins}",
        f"- Test environment variables set: {variables}",
        f"- Verifier: {statement.verifier.software}, uid {statement.verifier.os_uid}",
        "- Captured state values are never recorded; reports note only whether a value changed.",
        "",
    ]


def _instructions(statement: VerdictStatement, bundle_name: str) -> list[str]:
    lines = [
        "## Check, replay and review",
        "",
        "```bash",
        "# Prove the verdict is authentic, using a public key you trust:",
        f"ow check --verdict {bundle_name}/verdict.json \\",
        f"  --candidate {bundle_name}/candidate.json --public-key verifier.pub",
    ]
    if statement.report is not None:
        lines += [
            "# Re-run every arm offline against the same source tree:",
            f"ow replay {bundle_name}/manifest.json --project PATH/TO/PROJECT "
            "--public-key verifier.pub",
        ]
    lines += [
        "# Record your decision: accepted, rejected (with a reason) or needs-more-evidence:",
        f'ow review {bundle_name} --decision accepted --reason "reproduced locally"',
        "```",
    ]
    return lines
