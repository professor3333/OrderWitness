"""Draft a benchmark incident from a recorded order-dependent pair.

The draft collects the project, checks that the victim passes alone, runs the
polluter before the victim once to learn the target failure signature, and
reconstructs a seeded order around the pair. It replays that order once: an
unrelated test that does not pass is not a plausible predecessor, so it is
dropped and the order redrawn, a bounded number of times. A draft is not yet
evidence: it qualifies only once ``ow confirm`` reproduces it in every fresh
trial.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from orderwitness.curation.reconstruct import reconstruct_order
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Outcome, Phase, ProbeResult
from orderwitness.models.incident import IncidentManifest, Provenance, RunnerConfig, Workspace
from orderwitness.probe.classify import classify, victim_failure
from orderwitness.sandbox.receipt import CollectionResult, RunReceipt

DEFAULT_UNRELATED = 12
MAX_REDRAWS = 3


class DraftStatus(StrEnum):
    DRAFTED = "drafted"
    COLLECTION_FAILED = "collection_failed"
    PAIR_NOT_COLLECTED = "pair_not_collected"
    VICTIM_FAILS_ALONE = "victim_fails_alone"
    PAIR_PASSES = "pair_passes"
    INVALID_RUN = "invalid_run"
    NO_SIGNATURE = "no_signature"
    ORDER_DOES_NOT_FAIL = "order_does_not_fail"
    """The reconstructed order, with clean predecessors, did not fail with the target."""
    UNCLEAN_ORDER = "unclean_order"
    """Unrelated tests kept failing after every redraw."""


class DraftRunner(Protocol):
    def collect(self, project: Path, paths: Sequence[str] = ()) -> CollectionResult: ...

    def run(self, project: Path, order: Sequence[str]) -> RunReceipt: ...


class Draft(StrictModel):
    status: DraftStatus
    reason: str
    collected: int = 0
    incident: IncidentManifest | None = None
    dropped: tuple[str, ...] = ()
    """Unrelated tests left out because they did not pass in a replay of the order."""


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
        return Draft(
            status=DraftStatus.COLLECTION_FAILED,
            reason=collection_failure(collection),
            collected=len(collected),
        )
    missing = [node for node in (polluter, victim) if node not in collected]
    if missing:
        return Draft(
            status=DraftStatus.PAIR_NOT_COLLECTED,
            reason=f"not collected: {', '.join(missing)}",
            collected=len(collected),
        )
    alone = victim_failure(runner.run(project, (victim,)), victim)
    if alone.result is not ProbeResult.PASS:
        if alone.reason is not None:
            detail = f"invalid run ({alone.reason.value})"
        elif alone.victim_signature is not None:
            s = alone.victim_signature
            detail = f"fails in {s.phase.value} with {s.exception_type} at {s.location}"
        else:
            detail = "fails without a recordable signature"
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
    target = pair.victim_signature
    drawn = draw_clean_order(
        runner,
        project,
        collected,
        lambda pool: reconstruct_order(
            pool,
            polluter,
            victim,
            unrelated=min(unrelated, len(set(pool) - {polluter, victim})),
            seed=seed,
        ),
        keep=(polluter,),
    )
    if drawn.receipt is None:
        return Draft(
            status=DraftStatus.UNCLEAN_ORDER,
            reason=f"unrelated tests kept failing after {MAX_REDRAWS} redraws",
            collected=len(collected),
            dropped=drawn.dropped,
        )
    order, receipt, dropped = drawn.order, drawn.receipt, drawn.dropped
    observed = classify(receipt, victim, target)
    if observed.result is not ProbeResult.TARGET_FAIL:
        detail = observed.reason.value if observed.reason else observed.result.value
        return Draft(
            status=DraftStatus.ORDER_DOES_NOT_FAIL,
            reason=f"the reconstructed order gave {detail} for the victim, not the target",
            collected=len(collected),
            dropped=dropped,
        )
    incident = IncidentManifest(
        schema_version=1,
        repository=repository,
        revision=revision,
        runner=runner_config,
        order=order,
        victim=victim,
        signature=target,
        provenance=Provenance.RECONSTRUCTED,
    )
    return Draft(
        status=DraftStatus.DRAFTED,
        reason=(
            "victim passes alone, fails after the polluter and in the reconstructed order at "
            f"{target.location}"
        ),
        collected=len(collected),
        incident=incident,
        dropped=dropped,
    )


@dataclass(frozen=True)
class DrawnOrder:
    """An order whose unrelated tests all passed, and the replay that showed it.

    ``receipt`` is ``None`` when unrelated tests kept failing after every redraw.
    """

    order: tuple[str, ...]
    receipt: RunReceipt | None
    dropped: tuple[str, ...]


def draw_clean_order(
    runner: DraftRunner,
    project: Path,
    collected: Sequence[str],
    draw: Callable[[Sequence[str]], tuple[str, ...]],
    *,
    keep: Sequence[str] = (),
) -> DrawnOrder:
    """Replay the order ``draw`` gives, dropping unrelated tests that do not pass and drawing again.

    The last test of the order is its victim. It and the tests in ``keep`` are never dropped. When
    one of those is what cut a replay short, no other draw would help, so the replay is returned
    as it is, and its receipt says that it did not complete.
    """
    dropped: list[str] = []
    order: tuple[str, ...] = ()
    for _ in range(MAX_REDRAWS + 1):
        order = draw([node for node in collected if node not in dropped])
        receipt = runner.run(project, order)
        unclean = [node for node in _did_not_pass(receipt, order[:-1]) if node not in keep]
        if not unclean:
            return DrawnOrder(order=order, receipt=receipt, dropped=tuple(dropped))
        dropped.extend(unclean)
    return DrawnOrder(order=order, receipt=None, dropped=tuple(dropped))


def _did_not_pass(receipt: RunReceipt, tests: Sequence[str]) -> list[str]:
    """The tests that ran and did not pass, in order.

    A replay that was cut short, by the time limit or a crash, says nothing about the tests it
    never reached. It ends with the test that was running: the first one without a teardown.
    """
    if receipt.collection is None:
        return []
    found = []
    for node in tests:
        if _clean(receipt, node):
            continue
        found.append(node)
        finished = any(p.when is Phase.TEARDOWN for p in receipt.phases(node))
        if not receipt.completed and not finished:
            break
    return found


def _clean(receipt: RunReceipt, node: str) -> bool:
    phases = receipt.phases(node)
    return len(phases) == 3 and all(p.outcome is Outcome.PASSED for p in phases)


def collection_failure(collection: CollectionResult) -> str:
    if collection.timed_out:
        return f"collection timed out after {collection.wall_ms / 1000:.0f} s"
    if collection.collect_errors:
        shown = ", ".join(collection.collect_errors[:3])
        more = len(collection.collect_errors) - 3
        return f"collection errors in {shown}" + (f" and {more} more" if more > 0 else "")
    lines = [line.strip() for line in collection.output_tail.splitlines() if line.strip()]
    tail = " | ".join(lines[-3:])[:300]
    return f"collection exited with status {collection.exit_code}: {tail}"


def runner_config(
    python_version: str,
    pytest_version: str,
    *,
    hash_seed: str = "0",
    disabled_plugins: Sequence[str] = (),
    environment: Mapping[str, str] | None = None,
    workspace: Workspace = Workspace.READ_ONLY,
    source_roots: Sequence[str] = (),
    distributions: Sequence[str] = (),
) -> RunnerConfig:
    return RunnerConfig(
        python_version=python_version,
        pytest_version=pytest_version,
        hash_seed=hash_seed,
        disabled_plugins=tuple(disabled_plugins),
        environment=dict(environment or {}),
        workspace=workspace,
        source_roots=tuple(source_roots),
        distributions=tuple(distributions),
    )
