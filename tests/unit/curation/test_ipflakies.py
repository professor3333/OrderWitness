import hashlib
from pathlib import Path

import pytest

from orderwitness.curation.ipflakies import (
    DatasetError,
    Exclusion,
    load_rows,
    repositories,
    sample,
)

HEADER = (
    "Project_Name,Project_URL,Project_Hash,Test_id,Detected,Have_Patch,OD_Type,"
    "Polluter_or_Setter,Cleaner"
)
A = "https://github.com/owner/alpha"
B = "https://github.com/owner/beta"
C = "https://github.com/owner/gamma"
SHA = "a" * 40
ROWS = [
    f"alpha,{A},{SHA},t.py::test_v1,True,True,victim,t.py::test_p2,",
    f"alpha,{A},{SHA},t.py::test_v1,True,True,victim,t.py::test_p1,t.py::test_cleaner",
    f"alpha,{A},{SHA},t.py::test_v1,True,True,victim,t.py::test_p1,",
    f"alpha,{A},{SHA},t.py::test_v2,True,True,victim,t.py::test_p1,",
    f"beta,{B},{'b' * 40},t.py::test_v,True,False,victim,t.py::test_p,",
    f"beta,{B},{'b' * 40},t.py::test_brittle,True,False,brittle,t.py::test_setter,",
    f"beta,{B},{'b' * 40},t.py::test_undetected,False,False,victim,t.py::test_p,",
    f"beta,{B},{'b' * 40},t.py::test_unknown_polluter,True,False,victim,,",
    f"gamma,{C},{'c' * 40},t.py::test_v,True,False,victim,t.py::test_p,",
    f"other,{C},{'c' * 40},x.py::test_v,True,False,victim,x.py::test_p,",
]


def write(tmp_path: Path, lines: list[str]) -> tuple[Path, str]:
    path = tmp_path / "Minimized.csv"
    data = ("\n".join([HEADER, *lines]) + "\n").encode()
    path.write_bytes(data)
    return path, hashlib.md5(data, usedforsecurity=False).hexdigest()


def rows(tmp_path: Path) -> list[dict[str, str]]:
    path, md5 = write(tmp_path, ROWS)
    return load_rows(path, expected_md5=md5)


def test_only_detected_victims_with_a_polluter_are_candidates(tmp_path: Path) -> None:
    repos = repositories(rows(tmp_path))
    assert [r.url for r in repos] == [A, B, C]
    alpha = repos[0]
    assert [(p.victim, p.polluters) for p in alpha.pairs] == [
        ("t.py::test_v1", ("t.py::test_p1", "t.py::test_p2")),
        ("t.py::test_v2", ("t.py::test_p1",)),
    ]
    assert [p.victim for p in repos[1].pairs] == ["t.py::test_v"]


def test_sample_is_a_seeded_order_with_counts_and_attribution(tmp_path: Path) -> None:
    data = rows(tmp_path)
    first = sample(data, seed=7)
    assert first == sample(data, seed=7)
    assert sorted(r.url for r in first.order) == [A, B]
    assert (first.counts.rows, first.counts.filtered_rows) == (10, 7)
    assert (first.counts.victims, first.counts.repositories) == (5, 3)
    assert "CC BY 4.0" in first.attribution
    assert "Modified" in first.attribution
    orders = {tuple(r.url for r in sample(data, seed=s).order) for s in range(20)}
    assert [e.url for e in first.excluded] == [C]
    assert "2 different projects" in first.excluded[0].reason
    assert len(orders) > 1


def test_exclusions_are_recorded_and_must_be_candidates(tmp_path: Path) -> None:
    data = rows(tmp_path)
    picked = Exclusion(url=A, reason="screened by hand before sampling")
    result = sample(data, seed=7, excluded=[picked])
    assert [r.url for r in result.order] == [B]
    assert result.excluded[0] == picked
    with pytest.raises(DatasetError, match="not candidates"):
        sample(data, seed=7, excluded=[Exclusion(url="https://example.invalid/x", reason="?")])


def test_an_altered_file_is_refused(tmp_path: Path) -> None:
    path, _ = write(tmp_path, ROWS)
    with pytest.raises(DatasetError, match="has MD5"):
        load_rows(path)
    with pytest.raises(DatasetError, match="cannot read"):
        load_rows(tmp_path / "missing.csv")
    other, md5 = write(tmp_path, [])
    with pytest.raises(DatasetError, match="expected columns"):
        load_rows(other, expected_md5=md5)


def test_the_published_file_reproduces_the_blueprint_counts() -> None:
    path = Path(__file__).resolve().parents[3] / "data" / "raw" / "Minimized.csv"
    if not path.exists():
        pytest.skip("the iPFlakies CSV is not downloaded (data/raw is git-ignored)")
    result = sample(load_rows(path), seed=0)
    assert result.counts.model_dump() == {
        "rows": 17536,
        "filtered_rows": 12441,
        "victims": 563,
        "repositories": 158,
    }
