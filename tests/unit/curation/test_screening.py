from pathlib import Path

import pytest

from orderwitness.curation.ipflakies import ScreeningSample, load_rows, sample
from orderwitness.curation.screening import (
    LedgerError,
    PairOutcome,
    ScreeningRecord,
    ScreeningStatus,
    append_record,
    read_records,
    summary,
)
from tests.unit.curation.test_ipflakies import ROWS, write


@pytest.fixture
def screening_sample(tmp_path: Path) -> ScreeningSample:
    path, md5 = write(tmp_path, ROWS)
    return sample(load_rows(path, expected_md5=md5), seed=7)


def record(
    s: ScreeningSample, position: int, status: ScreeningStatus, **kw: object
) -> ScreeningRecord:
    repo = s.order[position]
    fields: dict[str, object] = {
        "schema_version": 1,
        "position": position,
        "url": repo.url,
        "revision": repo.revision,
        "status": status,
        "reason": "because",
        "recorded_on": "2026-12-06",
    }
    fields.update(kw)
    return ScreeningRecord(**fields)  # type: ignore[arg-type]


def test_records_follow_the_sample_order(screening_sample: ScreeningSample, tmp_path: Path) -> None:
    ledger = tmp_path / "records.jsonl"
    first = record(screening_sample, 0, ScreeningStatus.BUILD_FAILED)
    append_record(ledger, screening_sample, first)
    victim = screening_sample.order[1].pairs[0]
    second = record(
        screening_sample,
        1,
        ScreeningStatus.REPRODUCED,
        pairs=(
            PairOutcome(
                victim=victim.victim,
                polluter=victim.polluters[0],
                status=ScreeningStatus.REPRODUCED,
                reason="confirmed 3/3",
            ),
        ),
    )
    append_record(ledger, screening_sample, second)
    assert read_records(ledger) == (first, second)
    counts = summary(screening_sample, read_records(ledger))
    assert (counts["sampled"], counts["screened"]) == (2, 2)
    assert (counts["build_failed"], counts["reproduced"], counts["pair_passes"]) == (1, 1, 0)


def test_gaps_wrong_repositories_and_unknown_victims_are_refused(
    screening_sample: ScreeningSample, tmp_path: Path
) -> None:
    ledger = tmp_path / "records.jsonl"
    with pytest.raises(LedgerError, match="no gaps"):
        append_record(
            ledger, screening_sample, record(screening_sample, 1, ScreeningStatus.PAIR_PASSES)
        )
    wrong = record(screening_sample, 0, ScreeningStatus.PAIR_PASSES).model_copy(
        update={"url": screening_sample.order[1].url}
    )
    with pytest.raises(LedgerError, match="position 0 is"):
        append_record(ledger, screening_sample, wrong)
    stranger = PairOutcome(
        victim="t.py::test_never_recorded",
        polluter="t.py::test_p",
        status=ScreeningStatus.PAIR_PASSES,
        reason="x",
    )
    with pytest.raises(LedgerError, match="does not record"):
        append_record(
            ledger,
            screening_sample,
            record(screening_sample, 0, ScreeningStatus.PAIR_PASSES, pairs=(stranger,)),
        )
    assert read_records(ledger) == ()


def test_an_edited_ledger_is_refused(screening_sample: ScreeningSample, tmp_path: Path) -> None:
    ledger = tmp_path / "records.jsonl"
    append_record(
        ledger, screening_sample, record(screening_sample, 0, ScreeningStatus.BUILD_FAILED)
    )
    append_record(
        ledger, screening_sample, record(screening_sample, 1, ScreeningStatus.PAIR_PASSES)
    )
    first, second = ledger.read_text().splitlines()
    ledger.write_text(second + "\n" + first + "\n")
    with pytest.raises(LedgerError, match="out of sample order"):
        read_records(ledger)
    ledger.write_text("{}\n")
    with pytest.raises(LedgerError, match="not a valid record"):
        read_records(ledger)
