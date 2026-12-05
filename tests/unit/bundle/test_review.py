import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.bundle.manifest import Bundle, BundleError, export_bundle
from orderwitness.bundle.review import (
    Decision,
    append_review,
    disposition,
    read_reviews,
)
from tests.unit.bundle.test_bundle_manifest import pem
from tests.unit.verdicts import Keys, signed_json, statement


@pytest.fixture
def bundle(keys: Keys, tmp_path: Path) -> Bundle:
    return export_bundle(
        signed_json(keys[0], statement(keys[1])), pem(keys[1]), tmp_path / "bundle"
    )


def at(hour: int) -> datetime:
    return datetime(2026, 12, 5, hour, 0, tzinfo=UTC)


def test_decisions_append_and_the_latest_is_in_force(bundle: Bundle) -> None:
    assert disposition(read_reviews(bundle)) is None
    append_review(bundle, Decision.NEEDS_MORE_EVIDENCE, "want an amd64 run", now=lambda: at(9))
    append_review(bundle, Decision.ACCEPTED, "reproduced locally", "maintainer", now=lambda: at(10))
    reviews = read_reviews(bundle)
    assert [r.sequence for r in reviews] == [0, 1]
    current = disposition(reviews)
    assert current is not None
    assert (current.decision, current.reason, current.reviewer) == (
        Decision.ACCEPTED,
        "reproduced locally",
        "maintainer",
    )
    assert current.recorded_at == "2026-12-05T10:00:00Z"
    assert current.manifest_sha256 == bundle.manifest_sha256


def test_a_rejection_needs_a_reason(bundle: Bundle) -> None:
    with pytest.raises(ValidationError, match="needs a reason"):
        append_review(bundle, Decision.REJECTED, "   ")
    append_review(bundle, Decision.REJECTED, "the polluter's fixture was already fixed upstream")
    assert len(read_reviews(bundle)) == 1


def test_edited_or_reordered_logs_are_refused(bundle: Bundle) -> None:
    append_review(bundle, Decision.ACCEPTED, "ok")
    append_review(bundle, Decision.REJECTED, "changed my mind")
    log = bundle.directory / "reviews.jsonl"
    first, second = log.read_text().splitlines()
    log.write_text(second + "\n" + first + "\n")
    with pytest.raises(BundleError, match="out of sequence"):
        read_reviews(bundle)
    entry = json.loads(first)
    entry["manifest_sha256"] = "0" * 64
    log.write_text(json.dumps(entry) + "\n")
    with pytest.raises(BundleError, match="reviews a different bundle"):
        read_reviews(bundle)
    log.write_text("not json\n")
    with pytest.raises(BundleError, match="line 1 is not a valid review"):
        read_reviews(bundle)


def test_multi_line_text_is_refused(bundle: Bundle) -> None:
    with pytest.raises(ValidationError, match="single lines"):
        append_review(bundle, Decision.ACCEPTED, "fine\nfake second entry")
