"""Signed bundles about a repository on github.com, for the publishing tests."""

import json
from pathlib import Path
from typing import Any

from orderwitness.bundle.manifest import Bundle, export_bundle
from orderwitness.models import ProbeResult, Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.probe.witness import Recipe
from orderwitness.verifier.manifest import StaleReason
from tests.unit.bundle.test_bundle_manifest import pem
from tests.unit.models.test_candidate import data as candidate_data
from tests.unit.verdicts import Keys, report, signed_json, statement

REPOSITORY = "https://github.com/owner/project"
SHA = "a" * 40
OUTCOMES: dict[Verdict, dict[Any, ProbeResult]] = {
    Verdict.MECHANISM_SUPPORTED: {},
    Verdict.ORDER_WITNESS_ONLY: {Recipe.TRANSFER: ProbeResult.PASS},
    Verdict.INCONCLUSIVE: {Recipe.PAIR: ProbeResult.PASS},
}


def on_github(repository: str = REPOSITORY) -> Candidate:
    data = candidate_data()
    data["incident"]["repository"] = repository
    return Candidate.model_validate_json(json.dumps(data))


def github_bundle(
    keys: Keys,
    out: Path,
    verdict: Verdict = Verdict.MECHANISM_SUPPORTED,
    repository: str = REPOSITORY,
) -> Bundle:
    c = on_github(repository)
    fields: dict[str, Any] = {"candidate": c, "candidate_digest": c.digest(), "verdict": verdict}
    if verdict is Verdict.STALE:
        fields |= {
            "stale_reasons": (StaleReason.PROJECT_TREE_CHANGED,),
            "report": None,
            "project_tree_after": None,
        }
    else:
        fields["report"] = report(OUTCOMES[verdict])
    return export_bundle(signed_json(keys[0], statement(keys[1], **fields)), pem(keys[1]), out)
