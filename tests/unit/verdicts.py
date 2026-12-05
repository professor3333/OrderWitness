"""Builders for candidates, trial reports and signed verdicts in unit tests."""

import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from orderwitness.models import ProbeResult, Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.probe.classify import Observation
from orderwitness.probe.mechanism import EXPECTED, MechanismReport, mechanism_schedule
from orderwitness.probe.witness import Trial
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key, load_private_key
from orderwitness.verifier.manifest import SignedVerdict, VerdictStatement, VerifierIdentity
from orderwitness.verifier.signing import key_id, load_public_key, sign
from tests.unit.models.test_candidate import data as candidate_data

IMAGE = "sha256:" + "c" * 64
TREE = "b" * 64
Keys = tuple[Ed25519PrivateKey, Ed25519PublicKey]


def make_keys(directory: Path) -> Keys:
    generate_key(directory)
    public = load_public_key((directory / PUBLIC_KEY_FILE).read_bytes())
    return load_private_key(directory), public


def candidate() -> Candidate:
    return Candidate.model_validate_json(json.dumps(candidate_data()))


def report(
    results: dict[Any, ProbeResult] | None = None, image: str = IMAGE, seed: int = 7
) -> MechanismReport:
    """A trial report laid out in the schedule ``seed`` determines, as the verifier runs it."""
    c = candidate()
    outcomes = {**EXPECTED, **(results or {})}
    trials = [
        Trial(
            index=index,
            recipe=recipe,
            observation=Observation(result=outcomes[recipe]),
            actual_order=(),
            wall_ms=10,
            image=image,
        )
        for index, recipe in enumerate(mechanism_schedule(seed))
    ]
    return MechanismReport(
        polluter=c.polluter,
        victim=c.incident.victim,
        target=c.incident.signature,
        handle=c.handle,
        seed=seed,
        trials_per_arm=3,
        trials=tuple(trials),
    )


def statement(public: Ed25519PublicKey, **overrides: Any) -> VerdictStatement:
    c = candidate()
    fields: dict[str, Any] = {
        "schema_version": 1,
        "candidate": c,
        "candidate_digest": c.digest(),
        "verdict": Verdict.MECHANISM_SUPPORTED,
        "project_tree_before": TREE,
        "project_tree_after": TREE,
        "report": report(),
        "verifier": VerifierIdentity(
            key_id=key_id(public), software="orderwitness test", os_uid=501
        ),
        "issued_at": "2026-12-05T09:30:00Z",
    }
    fields.update(overrides)
    return VerdictStatement(**fields)


def signed(private: Ed25519PrivateKey, s: VerdictStatement) -> SignedVerdict:
    return SignedVerdict(statement=s, signature=sign(private, s.model_dump(mode="json")))


def signed_json(private: Ed25519PrivateKey, s: VerdictStatement) -> str:
    return signed(private, s).model_dump_json()
