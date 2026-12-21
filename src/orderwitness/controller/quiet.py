"""Replays with the model unloaded: a hook runs before every replay (ADR 0026)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from orderwitness.ledger.metered import InterveningRunner, ObservingRunner
from orderwitness.sandbox.intervention import Intervention
from orderwitness.sandbox.receipt import RunReceipt


class QuietRunner:
    """A runner that calls ``before`` ahead of every replay, such as a model's ``release``.

    Every arm of a comparison then replays on a machine holding no model, so a replay's
    outcome and duration cannot depend on whether a model is part of the arm.
    """

    def __init__(self, inner: InterveningRunner, before: Callable[[], None]) -> None:
        self.inner = inner
        self.before = before

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        *,
        observe: str | None = None,
    ) -> RunReceipt:
        self.before()
        if observe is None:
            return self.inner.run(project, order, intervention)
        return cast(ObservingRunner, self.inner).run(project, order, intervention, observe=observe)
