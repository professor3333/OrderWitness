"""The iPFlakies dataset: verify, filter and sample it for screening.

Wang, Chen and Lam, *iPFlakies*, ``ipflakies_dataset``, doi:10.5281/zenodo.6176417,
CC BY 4.0. Derived files keep the attribution and say how the data was modified.
The CSV is read as data and never redistributed.
"""

from __future__ import annotations

import csv
import hashlib
import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Literal

from pydantic import Field

from orderwitness.models.base import StrictModel
from orderwitness.models.incident import GitSha, NodeId

MINIMIZED_FILE = "Minimized.csv"
MINIMIZED_MD5 = "a296824cde2407393867140f2ddb9f2b"
ATTRIBUTION = (
    "Derived from ipflakies_dataset by Wang, Chen and Lam (doi:10.5281/zenodo.6176417), "
    "licensed CC BY 4.0. Modified: filtered to detected victims with a recorded polluter, "
    "grouped by repository and reordered by a seeded shuffle."
)
FILTER = "Detected == True and OD_Type == victim and Polluter_or_Setter is not empty"


class DatasetError(Exception):
    """The dataset file is missing, altered or not in the expected format."""


class DatasetPair(StrictModel):
    """One recorded victim and every polluter the dataset records for it."""

    victim: NodeId
    polluters: tuple[NodeId, ...] = Field(min_length=1)


class DatasetRepository(StrictModel):
    names: tuple[str, ...] = Field(min_length=1)
    """Project names the dataset gives this repository; more than one means its rows are muddled."""
    url: str
    revision: GitSha
    pairs: tuple[DatasetPair, ...] = Field(min_length=1)

    @property
    def consistent(self) -> bool:
        return len(self.names) == 1


class Counts(StrictModel):
    rows: int
    filtered_rows: int
    victims: int
    repositories: int


class Exclusion(StrictModel):
    url: str
    reason: str


class ScreeningSample(StrictModel):
    """A pre-registered screening order: repositories are screened in this order, none skipped."""

    format: Literal["orderwitness-screening-sample"]
    attribution: str
    minimized_md5: str
    filter: str
    counts: Counts
    seed: int
    excluded: tuple[Exclusion, ...]
    order: tuple[DatasetRepository, ...]


def load_rows(path: Path, *, expected_md5: str = MINIMIZED_MD5) -> list[dict[str, str]]:
    """Read ``Minimized.csv`` after checking it is the published file."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise DatasetError(f"cannot read {path}: {error.strerror}") from error
    digest = hashlib.md5(data, usedforsecurity=False).hexdigest()
    if digest != expected_md5:
        raise DatasetError(f"{path.name} has MD5 {digest}, expected {expected_md5}")
    rows = list(csv.DictReader(data.decode("utf-8").splitlines()))
    required = {"Project_Name", "Project_URL", "Project_Hash", "Test_id", "Detected", "OD_Type"}
    if not rows or not required | {"Polluter_or_Setter"} <= set(rows[0]):
        raise DatasetError(f"{path.name} does not have the expected columns")
    return rows


def repositories(rows: Iterable[Mapping[str, str]]) -> tuple[DatasetRepository, ...]:
    """Detected victims with a recorded polluter, grouped by repository and revision."""
    polluters: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    names: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in rows:
        polluter = row["Polluter_or_Setter"].strip()
        if row["Detected"] != "True" or row["OD_Type"] != "victim" or not polluter:
            continue
        key = (row["Project_URL"], row["Project_Hash"])
        polluters[key][row["Test_id"]].add(polluter)
        names[key].add(row["Project_Name"])
    return tuple(
        DatasetRepository(
            names=tuple(sorted(names[(url, revision)])),
            url=url,
            revision=revision,
            pairs=tuple(
                DatasetPair(victim=victim, polluters=tuple(sorted(found)))
                for victim, found in sorted(victims.items())
            ),
        )
        for (url, revision), victims in sorted(polluters.items())
    )


def counts(rows: Sequence[Mapping[str, str]], repos: Sequence[DatasetRepository]) -> Counts:
    filtered = sum(
        1
        for row in rows
        if row["Detected"] == "True"
        and row["OD_Type"] == "victim"
        and row["Polluter_or_Setter"].strip()
    )
    return Counts(
        rows=len(rows),
        filtered_rows=filtered,
        victims=sum(len(repo.pairs) for repo in repos),
        repositories=len(repos),
    )


def sample(
    rows: Sequence[Mapping[str, str]],
    *,
    seed: int,
    excluded: Sequence[Exclusion] = (),
) -> ScreeningSample:
    """Shuffle every candidate repository with ``seed``, leaving out the excluded ones.

    A repository whose rows name several different projects cannot be
    attributed, so it is excluded automatically and the reason recorded.
    """
    repos = repositories(rows)
    unknown = {e.url for e in excluded} - {repo.url for repo in repos}
    if unknown:
        raise DatasetError(f"excluded repositories are not candidates: {sorted(unknown)}")
    muddled = [
        Exclusion(
            url=repo.url,
            reason=(
                f"the dataset lists {len(repo.names)} different projects under this URL and "
                f"revision ({', '.join(repo.names)}), so its rows cannot be attributed"
            ),
        )
        for repo in repos
        if not repo.consistent
    ]
    excluded = (*excluded, *muddled)
    skip = {exclusion.url for exclusion in excluded}
    order = [repo for repo in repos if repo.url not in skip]
    random.Random(seed).shuffle(order)  # noqa: S311 - reproducible sampling, not secrecy
    return ScreeningSample(
        format="orderwitness-screening-sample",
        attribution=ATTRIBUTION,
        minimized_md5=MINIMIZED_MD5,
        filter=FILTER,
        counts=counts(rows, repos),
        seed=seed,
        excluded=tuple(excluded),
        order=tuple(order),
    )
