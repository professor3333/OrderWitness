"""The plain search: the same tools and handles as the fixed policy, without the static reading."""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from orderwitness.context.rank import RankedTest
from orderwitness.context.writes import StateWrite, WriteKind
from orderwitness.controller.job import (
    MAX_STATES,
    JobEnd,
    JobReport,
    JobStores,
    investigate,
    issue,
    job_policy,
)
from orderwitness.ledger.budget import DEFAULT_BUDGET
from orderwitness.ledger.store import Ledger
from orderwitness.models.handle import StateHandle
from orderwitness.probe.search import Strategy
from orderwitness.prompts import SYSTEM, TASK, load
from orderwitness.providers.scripted import ScriptedProvider
from orderwitness.tools.actions import ClaimLevel
from tests.unit.controller.world import (
    DECOY,
    IMAGE,
    NOISE,
    POLLUTER,
    SETTING,
    STATE,
    TREE,
    VICTIM,
    World,
    incident,
    ranking,
)
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_metered import ORDER

FOREIGN = StateHandle(kind="env", name="OW_AAA")
"""A key only another test writes, first by name."""


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        yield opened


def run(
    ledger: Ledger,
    tmp_path: Path,
    world: World,
    *,
    strategy: Strategy = Strategy.DDMIN,
    reading: Sequence[RankedTest] | None = None,
    provider: ScriptedProvider | None = None,
    named: frozenset[str] = frozenset(),
) -> JobReport:
    return investigate(
        ledger,
        JobStores.beside(tmp_path / "ledger.db"),
        world,
        incident(),
        Path("unused"),
        source_tree=TREE,
        image=IMAGE,
        ranking=ranking() if reading is None else reading,
        named=named,
        provider=provider,
        strategy=strategy,
    )


def with_foreign_key(*writes: StateHandle) -> list[RankedTest]:
    """The reading of ``ranking``, in which the second test also writes a key of its own."""
    reading = ranking(writes)
    write = StateWrite(kind=WriteKind.ENV_KEY, target=FOREIGN.name, line=3)
    reading[1] = RankedTest(nodeid=ORDER[1], score=2, reasons=("writes OW_AAA",), writes=(write,))
    return reading


def restored(world: World) -> list[str]:
    return [change.handle.name for _, change in world.calls if change is not None]


def test_a_plain_search_narrows_the_whole_order_and_tests_no_suspects(
    ledger: Ledger, tmp_path: Path
) -> None:
    plain, ranked = World(), World()
    report = run(ledger, tmp_path, plain)
    run(ledger, tmp_path, ranked, strategy=Strategy.RANKED)
    assert ranked.calls[2][0] == (POLLUTER, VICTIM)
    assert plain.calls[2][0] == (ORDER[0], ORDER[1], VICTIM)
    assert (report.end, report.submission is not None) == (JobEnd.SUBMITTED, True)
    assert report.submission is not None
    assert (
        report.submission.claim_level,
        report.submission.polluter,
        report.submission.handle,
    ) == (
        ClaimLevel.MECHANISM,
        POLLUTER,
        STATE,
    )


def test_a_plain_search_restores_every_key_by_name_whoever_writes_it(
    ledger: Ledger, tmp_path: Path
) -> None:
    reading = with_foreign_key(STATE, DECOY)
    plain, ranked = World(writes=(STATE, DECOY)), World(writes=(STATE, DECOY))
    named = frozenset({STATE.name})
    report = run(ledger, tmp_path, plain, reading=reading, named=named)
    run(ledger, tmp_path, ranked, reading=reading, named=named, strategy=Strategy.RANKED)
    assert restored(plain) == ["OW_AAA", "OW_DECOY", "OW_STATE"]
    assert restored(ranked) == ["OW_STATE"]
    assert report.submission is not None
    assert report.submission.handle == STATE


def test_a_plain_search_restores_observed_attributes_after_the_keys(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = World(writes=(DECOY,), rescuers=(SETTING,), observes=(NOISE, SETTING))
    report = run(ledger, tmp_path, world, reading=with_foreign_key(DECOY))
    assert restored(world) == ["OW_AAA", "OW_DECOY", NOISE.name, SETTING.name]
    assert report.submission is not None
    assert report.submission.handle == SETTING


def test_a_plain_job_is_told_nothing_about_which_test_writes_what() -> None:
    reading = with_foreign_key(STATE, DECOY)
    _, told = issue("job-1", incident(), reading, DEFAULT_BUDGET)
    _, plain = issue("job-1", incident(), reading, DEFAULT_BUDGET, Strategy.DDMIN)
    assert told.suspects
    assert all(option.writers for option in told.states)
    assert plain.suspects == ()
    assert [(option.handle.name, option.writers) for option in plain.states] == [
        ("OW_AAA", ()),
        ("OW_DECOY", ()),
        ("OW_STATE", ()),
    ]
    assert {option.handle for option in told.states} == {o.handle for o in plain.states}


def test_both_searches_issue_at_most_eight_keys_and_plain_keeps_the_first_by_name() -> None:
    many = [StateHandle(kind="env", name=f"OW_{letter}") for letter in "KJIHGFEDCBA"]
    _, told = issue("job-1", incident(), ranking(many), DEFAULT_BUDGET)
    _, plain = issue("job-1", incident(), ranking(many), DEFAULT_BUDGET, Strategy.DDMIN)
    assert [option.handle for option in told.states] == many[:MAX_STATES]
    assert [option.handle for option in plain.states] == sorted(many, key=lambda h: h.name)[:8]


def test_a_plain_search_is_another_policy_and_the_default_digest_does_not_name_it() -> None:
    prompts = load(SYSTEM), load(TASK)
    default = job_policy(None, DEFAULT_BUDGET, *prompts)
    assert job_policy(None, DEFAULT_BUDGET, *prompts, Strategy.RANKED) == default
    assert job_policy(None, DEFAULT_BUDGET, *prompts, Strategy.DDMIN) != default


def test_a_plain_search_takes_no_model(ledger: Ledger, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="a model chooses only"):
        run(ledger, tmp_path, World(), provider=ScriptedProvider([]))


def test_a_plain_job_run_again_pays_for_nothing(ledger: Ledger, tmp_path: Path) -> None:
    first = run(ledger, tmp_path, World())
    idle = World(stop_at=0)
    again = run(ledger, tmp_path, idle)
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert not idle.calls
