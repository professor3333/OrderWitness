"""Approvals and publications of advisory checks: approved for a while, posted once (ADR 0035)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.ledger import schema
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import MAX_APPROVAL_MS, Publication, PublicationState
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import START_MS, FakeClock, as_version
from tests.unit.ledger.test_store import raw

CHECK = "d" * 64
OTHER = "e" * 64
SHA = "a" * 40
HOUR = 3_600_000
URL = "https://github.com/owner/project/runs/8"


def approve(ledger: Ledger, check: str = CHECK, **changes: Any) -> Any:
    fields: dict[str, Any] = {
        "check_digest": check,
        "repository": "owner/project",
        "sha": SHA,
        "approver": "maintainer",
        "lasts_ms": 24 * HOUR,
    }
    return ledger.approve_check(**(fields | changes))


def dispatch(ledger: Ledger, check: str = CHECK, **changes: Any) -> Publication:
    fields: dict[str, Any] = {
        "check_digest": check,
        "repository": "owner/project",
        "repository_id": 11,
        "sha": SHA,
    }
    return ledger.dispatch_publication(**(fields | changes))


def test_an_approval_is_in_force_until_it_expires_and_the_latest_supersedes(
    ledger: Ledger, clock: FakeClock
) -> None:
    first = approve(ledger)
    assert (first.sequence, first.approved_ms, first.expires_ms) == (
        1,
        START_MS,
        START_MS + 24 * HOUR,
    )
    clock.advance(HOUR)
    second = approve(ledger, approver="owner", lasts_ms=HOUR)
    assert ledger.approval_in_force(CHECK) == second
    assert ledger.approval_in_force(OTHER) is None
    clock.advance(HOUR)
    assert ledger.approval_in_force(CHECK) is None
    assert ledger.approvals() == (first, second)


@pytest.mark.parametrize(
    "changes",
    [
        {"lasts_ms": 0},
        {"lasts_ms": MAX_APPROVAL_MS + 1},
        {"approver": ""},
        {"approver": "two\nlines"},
        {"repository": "not a repository"},
        {"sha": "A" * 40},
    ],
)
def test_an_approval_outside_its_rules_is_refused_and_not_stored(
    ledger: Ledger, changes: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        approve(ledger, **changes)
    assert ledger.approvals() == ()


def test_a_check_is_dispatched_once_and_only_while_approved(
    ledger: Ledger, clock: FakeClock
) -> None:
    with pytest.raises(LedgerError, match="no approval of check dddddddddddd is in force"):
        dispatch(ledger)
    approve(ledger)
    clock.advance(5)
    first = dispatch(ledger)
    assert (first.state, first.dispatched_ms) == (PublicationState.DISPATCHED, START_MS + 5)
    clock.advance(5)
    assert dispatch(ledger) == first
    assert ledger.publications() == (first,)


def test_a_check_approved_for_another_commit_is_not_dispatched(ledger: Ledger) -> None:
    approve(ledger, sha="b" * 40)
    with pytest.raises(LedgerError, match="was approved for owner/project at bbbbbbbbbbbb"):
        dispatch(ledger)
    assert ledger.publications() == ()


def test_a_published_check_keeps_its_first_record(ledger: Ledger, clock: FakeClock) -> None:
    approve(ledger)
    dispatch(ledger)
    clock.advance(7)
    published = ledger.record_published(CHECK, check_run_id=8, html_url=URL)
    assert (published.state, published.approval, published.check_run_id) == (
        PublicationState.PUBLISHED,
        1,
        8,
    )
    assert (published.html_url, published.published_ms) == (URL, START_MS + 7)
    assert ledger.record_published(CHECK, check_run_id=9, html_url=None) == published
    assert dispatch(ledger) == published
    assert ledger.publication(CHECK) == published


def test_a_check_is_recorded_as_published_only_after_dispatch_and_while_approved(
    ledger: Ledger, clock: FakeClock
) -> None:
    with pytest.raises(LedgerError, match="was never dispatched"):
        ledger.record_published(CHECK, check_run_id=8, html_url=URL)
    approve(ledger, lasts_ms=HOUR)
    dispatch(ledger)
    clock.advance(HOUR)
    with pytest.raises(LedgerError, match="is in force"):
        ledger.record_published(CHECK, check_run_id=8, html_url=URL)
    approve(ledger, approver="owner")
    assert ledger.record_published(CHECK, check_run_id=8, html_url=URL).approval == 2


def test_a_publication_carries_its_run_exactly_when_published() -> None:
    fields: dict[str, Any] = {
        "check_digest": CHECK,
        "repository": "owner/project",
        "repository_id": 11,
        "sha": SHA,
        "dispatched_ms": 0,
    }
    with pytest.raises(ValidationError, match="its approval, run ID and time, and only then"):
        Publication(**fields, state=PublicationState.PUBLISHED, check_run_id=8, published_ms=1)
    with pytest.raises(ValidationError, match="only a published check has a URL"):
        Publication(**fields, state=PublicationState.DISPATCHED, html_url=URL)
    with pytest.raises(ValidationError):
        Publication(
            **fields,
            state=PublicationState.PUBLISHED,
            approval=1,
            check_run_id=8,
            published_ms=1,
            html_url="http://github.com/owner/project/runs/8",
        )


def test_approvals_and_publications_only_move_forward(ledger: Ledger, ledger_path: Path) -> None:
    approve(ledger)
    dispatch(ledger)
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="approvals are never changed"):
        db.execute("UPDATE approvals SET approver = 'other'")
    with pytest.raises(sqlite3.IntegrityError, match="approvals are never deleted"):
        db.execute("DELETE FROM approvals")
    with pytest.raises(sqlite3.IntegrityError, match="only moves from dispatched to published"):
        db.execute("UPDATE publications SET repository = 'owner/other'")
    with pytest.raises(sqlite3.IntegrityError, match="publications are never deleted"):
        db.execute("DELETE FROM publications")
    ledger.record_published(CHECK, check_run_id=8, html_url=URL)
    with pytest.raises(sqlite3.IntegrityError, match="only moves from dispatched to published"):
        db.execute("UPDATE publications SET check_run_id = 9")


def test_a_version_4_ledger_opens_with_the_tables_added_and_reads_without(
    ledger_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(ledger_path, clock=clock):
        pass
    db = raw(ledger_path)
    as_version(db, 4)
    db.close()
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert reading.approvals() == ()
        assert reading.publications() == ()
        assert reading.approval_in_force(CHECK) is None
        assert reading.publication(CHECK) is None
    with Ledger.open(ledger_path, clock=clock) as ledger:
        approve(ledger)
    assert raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
