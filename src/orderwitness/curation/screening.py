"""The screening ledger: one record per sampled repository, in sample order, none skipped.

Screening yield is only honest if every sampled repository is accounted for,
including those that never built. Records are appended in the sample's order;
a gap or an out-of-order record is refused.
"""

from __future__ import annotations

import re
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, ValidationError

from orderwitness.curation.ipflakies import ScreeningSample
from orderwitness.models.base import StrictModel
from orderwitness.models.incident import GitSha, ImageDigest, NodeId, Version

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _check_date(value: str) -> str:
    if not _DATE.fullmatch(value):
        raise ValueError("must be a date like 2026-12-06")
    return value


IsoDate = Annotated[str, AfterValidator(_check_date)]


class ScreeningStatus(StrEnum):
    """How far a repository or pair got, in pipeline order."""

    SOURCE_UNAVAILABLE = "source_unavailable"
    UNSUPPORTED_PYTHON = "unsupported_python"
    BUILD_FAILED = "build_failed"
    COLLECTION_FAILED = "collection_failed"
    PAIR_NOT_COLLECTED = "pair_not_collected"
    VICTIM_FAILS_ALONE = "victim_fails_alone"
    PAIR_PASSES = "pair_passes"
    INVALID_RUN = "invalid_run"
    NO_SIGNATURE = "no_signature"
    NOT_CONFIRMED = "not_confirmed"
    REPRODUCED = "reproduced"


class LedgerError(Exception):
    """A record does not fit the sample or the ledger."""


class PairOutcome(StrictModel):
    victim: NodeId
    polluter: NodeId
    status: ScreeningStatus
    reason: str = Field(min_length=1, max_length=500)


class ScreeningRecord(StrictModel):
    schema_version: Literal[1]
    position: int = Field(ge=0)
    url: str
    revision: GitSha
    status: ScreeningStatus
    reason: str = Field(min_length=1, max_length=1000)
    python_version: Version | None = None
    pytest_version: Version | None = None
    image: ImageDigest | None = None
    pairs: tuple[PairOutcome, ...] = ()
    recorded_on: IsoDate


def read_records(path: Path) -> tuple[ScreeningRecord, ...]:
    if not path.exists():
        return ()
    records = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        try:
            records.append(ScreeningRecord.model_validate_json(line))
        except ValidationError as error:
            raise LedgerError(f"{path.name} line {number} is not a valid record") from error
        if records[-1].position != number - 1:
            raise LedgerError(f"{path.name} line {number} is out of sample order")
    return tuple(records)


def append_record(path: Path, sample: ScreeningSample, record: ScreeningRecord) -> None:
    """Append ``record`` if it is the next repository in the sample's order."""
    existing = read_records(path)
    if record.position != len(existing):
        raise LedgerError(
            f"the next record must be position {len(existing)}, the sample's order allows no gaps"
        )
    if record.position >= len(sample.order):
        raise LedgerError("every repository in the sample is already screened")
    expected = sample.order[record.position]
    if (record.url, record.revision) != (expected.url, expected.revision):
        raise LedgerError(
            f"position {record.position} is {expected.url} at {expected.revision[:7]}"
        )
    recorded = {pair.victim for pair in expected.pairs}
    unknown = [pair.victim for pair in record.pairs if pair.victim not in recorded]
    if unknown:
        raise LedgerError(f"victims the dataset does not record here: {unknown}")
    with path.open("a") as ledger:
        ledger.write(record.model_dump_json() + "\n")


def summary(sample: ScreeningSample, records: tuple[ScreeningRecord, ...]) -> dict[str, int]:
    """Screened repositories by status, with the totals the yield is computed from."""
    by_status = Counter(record.status.value for record in records)
    return {
        "sampled": len(sample.order),
        "screened": len(records),
        **{status.value: by_status.get(status.value, 0) for status in ScreeningStatus},
    }
