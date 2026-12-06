"""Draft a benchmark incident from a recorded order-dependent pair.

The draft collects the project, checks that the victim passes alone, runs the
polluter before the victim once to learn the target failure signature, and
reconstructs a seeded order around the pair. A draft is not yet evidence: it
qualifies only once ``ow confirm`` reproduces it in every fresh trial.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from orderwitness.curation.reconstruct import reconstruct_order
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult
from orderwitness.models.incident import IncidentManifest, Provenance, RunnerConfig
from orderwitness.probe.classify import victim_failure
from orderwitness.sandbox.receipt import CollectionResult, RunReceipt

DEFAULT_UNRELATED = 12


class DraftStatus(StrEnum):
    DRAFTED = "drafted"
    COLLECTION_FAILED = "collection_failed"
    PAIR_NOT_COLLECTED = "pair_not_collected"
    VICTIM_FAILS_ALONE = "victim_fails_alone"
    PAIR_PASSES = "pair_passes"
    INVALID_RUN = "invalid_run"
    NO_SIGNATURE = "no_signature"


class DraftRunner(Protocol):
    def collect(self, project: Path, paths: Sequence[str] = ()) -> CollectionResult: ...

    def run(self, project: Path, order: Sequence[str]) -> RunReceipt: ...


class Draft(StrictModel):
    status: DraftStatus
    reason: str
    collected: int = 0
    incident: IncidentManifest | None = None


def draft_incident(
    runner: DraftRunner,
    project: Path,
    *,
    repository: str,
    revision: str,
    runner_config: RunnerConfig,
    polluter: str,
    victim: str,
    seed: int,
    unrelated: int = DEFAULT_UNRELATED,
    paths: Sequence[str] = (),
) -> Draft:
    collection = runner.collect(project, paths)
    collected = collection.nodeids
    if not collection.complete:
        errors = ", ".join(collection.collect_errors[:3]) or "collection did not complete"
        return Draft(status=DraftStatus.COLLECTION_FAILED, reason=errors, collected=len(collected))
    missing = [node for node in (polluter, victim) if node not in collected]
    if missing:
        return Draft(
            status=DraftStatus.PAIR_NOT_COLLECTED,
            reason=f"not collected: {', '.join(missing)}",
            collected=len(collected),
        )
    alone = victim_failure(runner.run(project, (victim,)), victim)
    if alone.result is not ProbeResult.PASS:
        detail = alone.reason.value if alone.reason else alone.result.value
        return Draft(
            status=DraftStatus.VICTIM_FAILS_ALONE,
            reason=f"victim alone: {detail}",
            collected=len(collected),
        )
    pair = victim_failure(runner.run(project, (polluter, victim)), victim)
    if pair.result is ProbeResult.PASS:
        return Draft(
            status=DraftStatus.PAIR_PASSES,
            reason="the victim passed after the polluter",
            collected=len(collected),
        )
    if pair.result is ProbeResult.INVALID:
        return Draft(
            status=DraftStatus.INVALID_RUN,
            reason=f"pair run: {pair.reason.value if pair.reason else 'invalid'}",
            collected=len(collected),
        )
    if pair.victim_signature is None:
        return Draft(
            status=DraftStatus.NO_SIGNATURE,
            reason="the victim failed without a recordable signature",
            collected=len(collected),
        )
    others = len(set(collected) - {polluter, victim})
    order = reconstruct_order(
        collected, polluter, victim, unrelated=min(unrelated, others), seed=seed
    )
    incident = IncidentManifest(
        schema_version=1,
        repository=repository,
        revision=revision,
        runner=runner_config,
        order=order,
        victim=victim,
        signature=pair.victim_signature,
        provenance=Provenance.RECONSTRUCTED,
    )
    return Draft(
        status=DraftStatus.DRAFTED,
        reason=(
            f"victim passes alone and fails after the polluter at {pair.victim_signature.location}"
        ),
        collected=len(collected),
        incident=incident,
    )


def runner_config(
    python_version: str,
    pytest_version: str,
    *,
    hash_seed: str = "0",
    disabled_plugins: Sequence[str] = (),
    environment: Mapping[str, str] | None = None,
) -> RunnerConfig:
    return RunnerConfig(
        python_version=python_version,
        pytest_version=pytest_version,
        hash_seed=hash_seed,
        disabled_plugins=tuple(disabled_plugins),
        environment=dict(environment or {}),
    )
