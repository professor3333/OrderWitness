"""A scripted suite for job tests: which test pollutes, what it writes, what restores rescue.

Five tests run in captured order; the victim fails with the target failure exactly when the
polluter ran before it, unless a rescuing handle is restored at the victim's boundary. The
polluter can also change attributes the static reading does not see, which an observing
replay reports by name. The failure can instead need several tests together, the references
can be made to disagree, and the world can stop mid-probe like a killed worker.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from orderwitness.context.rank import RankedTest
from orderwitness.context.writes import StateWrite, WriteKind
from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox import Intervention, RunReceipt
from orderwitness.sandbox.container import ContainerRunnerError
from tests.unit.ledger.test_metered import ORDER, TARGET, WorkerStoppedError, observation
from tests.unit.probe.test_classify import clean, phase, receipt, sig

VICTIM = ORDER[-1]
POLLUTER = ORDER[2]
STATE = StateHandle(kind="env", name="OW_STATE")
DECOY = StateHandle(kind="env", name="OW_DECOY")
SETTING = StateHandle(kind="attr", name="app.config:MODE")
NOISE = StateHandle(kind="attr", name="app.cache:entries")
TREE = "a" * 64
IMAGE = "sha256:" + "b" * 64


def incident(order: Sequence[str] = ORDER) -> IncidentManifest:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/scripted",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
        "order": list(order),
        "victim": order[-1],
        "signature": TARGET.model_dump(mode="json"),
    }
    return IncidentManifest.model_validate_json(json.dumps(data))


def ranking(
    writes: Sequence[StateHandle] = (STATE,),
    *,
    score: int = 4,
    order: Sequence[str] = ORDER,
    tied: str | None = None,
) -> list[RankedTest]:
    """The static reading: the polluter writes ``writes``; ``tied`` scores the same."""
    ranked = []
    for nodeid in order[:-1]:
        if nodeid in (POLLUTER, tied):
            found = tuple(
                StateWrite(kind=WriteKind.ENV_KEY, target=handle.name, line=7 + index)
                for index, handle in enumerate(writes)
            )
            reasons = tuple(
                f"writes environment variable {w.target} (line {w.line})" for w in found
            )
            ranked.append(RankedTest(nodeid=nodeid, score=score, reasons=reasons, writes=found))
        else:
            ranked.append(RankedTest(nodeid=nodeid, score=0, reasons=("no write found",)))
    return ranked


class World:
    """The suite as a runner. Every receipt differs, as real wall times do."""

    def __init__(
        self,
        *,
        writes: Sequence[StateHandle] = (STATE,),
        rescuers: Sequence[StateHandle] = (STATE,),
        alone_fails: int = 0,
        stop_at: int | None = None,
        together: Sequence[str] = (POLLUTER,),
        observes: Sequence[StateHandle] = (),
        observing_fails: bool = True,
        times_out: Sequence[int] = (),
        will_not_start: Sequence[int] = (),
        wall_ms: int = 100,
    ) -> None:
        self.together = frozenset(together)
        self.writes = frozenset(writes)
        self.rescuers = frozenset(rescuers)
        self.alone_fails = alone_fails
        self.stop_at = stop_at
        self.observes = frozenset(observes)
        """Attributes the polluter changes that an observing replay names."""
        self.observing_fails = observing_fails
        """Whether the target failure survives being observed."""
        self.times_out = frozenset(times_out)
        """The indices of the calls that hit their time limit before the victim ran."""
        self.will_not_start = frozenset(will_not_start)
        """The indices of the calls whose guest cannot be started."""
        self.wall_ms = wall_ms
        """Each replay takes this long, and a millisecond more for every replay so far."""
        self.calls: list[tuple[tuple[str, ...], Intervention | None]] = []
        self.observed: list[int] = []
        """The indices of the calls that observed."""

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        *,
        observe: str | None = None,
    ) -> RunReceipt:
        if len(self.calls) == self.stop_at:
            raise WorkerStoppedError
        late = len(self.calls) in self.times_out
        requested = tuple(order)
        if observe is not None:
            self.observed.append(len(self.calls))
        self.calls.append((requested, intervention))
        if len(self.calls) - 1 in self.will_not_start:
            raise ContainerRunnerError("the container could not be started")
        victim = requested[-1]
        if late:
            cut = receipt(requested, [], timed_out=True, finished=False)
            return cut.model_copy(update={"wall_ms": self.wall_ms + len(self.calls)})
        phases: list[dict[str, Any]] = []
        for nodeid in requested[:-1]:
            phases += clean(nodeid)
        failing = self.together <= set(requested[:-1])
        if len(requested) == 1 and self.alone_fails:
            self.alone_fails -= 1
            failing = True
        polluted = POLLUTER in requested[:-1]
        if observe is not None:
            names = sorted(h.name for h in self.observes) if polluted else []
            phases.append(observation(observe, names))
            failing = failing and self.observing_fails
        if intervention is not None:
            handle = intervention.handle
            changed = polluted and (handle in self.writes or handle in self.observes)
            phases.append(
                {
                    "event": "intervention",
                    "mode": intervention.mode,
                    "kind": intervention.handle.kind,
                    "name": intervention.handle.name,
                    "node": intervention.node,
                    "changed": changed,
                }
            )
            if changed and handle in self.rescuers:
                failing = False
        if failing:
            phases += [
                phase(victim, "setup", "passed"),
                phase(victim, "call", "failed", sig()),
                phase(victim, "teardown", "passed"),
            ]
        else:
            phases += clean(victim)
        made = receipt(requested, phases)
        return made.model_copy(update={"wall_ms": self.wall_ms + len(self.calls)})
