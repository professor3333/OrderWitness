from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.curation.ipflakies import ScreeningSample, load_rows, sample
from orderwitness.curation.screening import (
    LedgerError,
    PairOutcome,
    ScreeningRecord,
    ScreeningStatus,
    append_record,
    first_position,
    read_records,
    repository_key,
    summary,
)
from tests.unit.curation.test_ipflakies import ROWS, SHA, A, write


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


@pytest.fixture
def repeated_sample(tmp_path: Path) -> ScreeningSample:
    """alpha appears twice, once with a trailing slash, as serpextract does in the real sample."""
    again = f"alpha,{A}/,{SHA},t.py::test_v1,True,True,victim,t.py::test_p1,"
    path, md5 = write(tmp_path, [*ROWS, again])
    return sample(load_rows(path, expected_md5=md5), seed=7)


def _alpha(s: ScreeningSample) -> tuple[int, int]:
    first, again = (i for i, repo in enumerate(s.order) if repo.url.rstrip("/") == A)
    return first, again


def _fill(ledger: Path, s: ScreeningSample, upto: int) -> None:
    """Record every position from the ledger's end up to ``upto``, duplicates as duplicates."""
    for position in range(len(read_records(ledger)), upto):
        if first_position(s, position) == position:
            append_record(ledger, s, record(s, position, ScreeningStatus.BUILD_FAILED))
        else:
            original = first_position(s, position)
            append_record(
                ledger,
                s,
                record(s, position, ScreeningStatus.DUPLICATE, duplicate_of=original),
            )


def test_a_repeated_repository_is_recorded_as_a_duplicate_and_left_out_of_the_yield(
    repeated_sample: ScreeningSample, tmp_path: Path
) -> None:
    first, again = _alpha(repeated_sample)
    assert first_position(repeated_sample, again) == first
    assert repository_key(f"{A}/", SHA) == repository_key(f"{A}.git", SHA)
    ledger = tmp_path / "records.jsonl"
    _fill(ledger, repeated_sample, again)
    with pytest.raises(LedgerError, match=f"record it as a duplicate of {first}"):
        append_record(
            ledger, repeated_sample, record(repeated_sample, again, ScreeningStatus.BUILD_FAILED)
        )
    wrong = record(repeated_sample, again, ScreeningStatus.DUPLICATE, duplicate_of=again - 1)
    if again - 1 != first:
        with pytest.raises(LedgerError, match="record it as a duplicate"):
            append_record(ledger, repeated_sample, wrong)
    _fill(ledger, repeated_sample, len(repeated_sample.order))
    records = read_records(ledger)
    assert records[again].duplicate_of == first
    counts = summary(repeated_sample, records)
    assert counts["sampled"] == len(repeated_sample.order) == 3
    assert (counts["repositories"], counts["screened"], counts["duplicate"]) == (2, 2, 1)
    assert counts["build_failed"] == 2


def test_a_duplicate_must_name_an_earlier_position_and_carry_no_screening(
    screening_sample: ScreeningSample, tmp_path: Path
) -> None:
    with pytest.raises(ValidationError, match="names an earlier position"):
        record(screening_sample, 1, ScreeningStatus.DUPLICATE)
    with pytest.raises(ValidationError, match="names an earlier position"):
        record(screening_sample, 1, ScreeningStatus.DUPLICATE, duplicate_of=1)
    with pytest.raises(ValidationError, match="no environment or pairs"):
        record(screening_sample, 1, ScreeningStatus.DUPLICATE, duplicate_of=0, python_version="3.8")
    with pytest.raises(ValidationError, match="only a duplicate"):
        record(screening_sample, 1, ScreeningStatus.BUILD_FAILED, duplicate_of=0)
    ledger = tmp_path / "records.jsonl"
    append_record(
        ledger, screening_sample, record(screening_sample, 0, ScreeningStatus.BUILD_FAILED)
    )
    with pytest.raises(LedgerError, match="repeats no earlier position"):
        append_record(
            ledger,
            screening_sample,
            record(screening_sample, 1, ScreeningStatus.DUPLICATE, duplicate_of=0),
        )


def test_an_ordinary_record_keeps_its_ledger_line_unchanged(
    screening_sample: ScreeningSample, tmp_path: Path
) -> None:
    ledger = tmp_path / "records.jsonl"
    append_record(
        ledger, screening_sample, record(screening_sample, 0, ScreeningStatus.BUILD_FAILED)
    )
    assert "duplicate_of" not in ledger.read_text()
