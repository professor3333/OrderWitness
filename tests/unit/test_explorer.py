"""The evidence explorer publishes exactly the committed results, and only checked verdicts."""

from __future__ import annotations

import json
import re
import shutil
from fnmatch import fnmatch
from pathlib import Path

import pytest

from orderwitness.explorer import (
    FIGURES,
    PAGE_FILES,
    SiteError,
    build,
    main,
    reproductions,
    verdicts,
)

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
PAGE = ROOT / "site"
ASSETS = ROOT / "docs" / "assets"


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site")
    build(RESULTS, PAGE, out, commit="0" * 40, figures=ASSETS)
    return out


def _evidence(site: Path) -> dict[str, list[dict[str, object]]]:
    data: dict[str, list[dict[str, object]]] = json.loads(
        (site / "data" / "evidence.json").read_text()
    )
    return data


def test_the_site_lists_every_signed_verdict_job_screening_record_and_reproduction(
    site: Path,
) -> None:
    evidence = _evidence(site)
    verdict_files = list(RESULTS.glob("signed/*.verdict.json")) + list(
        RESULTS.glob("*/signed/*.verdict.json")
    )
    jobs = sum(
        len(json.loads(path.read_text())["jobs"]) for path in RESULTS.glob("job-loop*/jobs.json")
    )
    screened = (RESULTS / "screening" / "records.jsonl").read_text().splitlines()
    reproductions = list((RESULTS / "reproduction").glob("*.json"))
    assert len(evidence["verdicts"]) == len(verdict_files)
    assert len(evidence["jobs"]) == jobs
    assert [row["position"] for row in evidence["screening"]] == list(range(len(screened)))
    assert len(evidence["reproductions"]) == len(reproductions)
    meta = json.loads((site / "data" / "meta.json").read_text())
    assert meta["commit"] == "0" * 40
    assert meta["supported"] == sum(
        json.loads(path.read_text())["statement"]["verdict"] == "mechanism_supported"
        for path in verdict_files
    )


def test_a_supported_verdict_shows_three_expected_trials_in_every_arm(site: Path) -> None:
    for row in _evidence(site)["verdicts"]:
        arms = row["arms"]
        assert isinstance(arms, dict)
        if row["verdict"] == "mechanism_supported":
            assert arms == {"alone": 3, "pair": 3, "restore": 3, "sham": 3, "transfer": 3}
        else:
            assert row["trials"] == 15
            assert arms["alone"] == 3
            assert arms["pair"] == 3
            assert sum(arms.values()) < 15


def test_controls_come_only_from_the_declared_folder_and_none_is_supported(site: Path) -> None:
    controls = [row for row in _evidence(site)["verdicts"] if row["role"] == "control"]
    assert controls
    assert {row["run"] for row in controls} == {"signed"}
    assert {row["verdict"] for row in controls} == {"order_witness_only"}


def test_each_job_carries_the_verdict_signed_for_its_own_claim(site: Path) -> None:
    evidence = _evidence(site)
    signed = {
        (row["run"], row["name"]): (row["handle"], row["verdict"])
        for row in evidence["verdicts"]
        if str(row["run"]).startswith("job-loop")
    }
    carrying = [job for job in evidence["jobs"] if job["signed"] is not None]
    assert {
        (job["run"], job["incident"]): (job["handle"], job["signed"]) for job in carrying
    } == signed
    assert len(carrying) == len(signed)
    # A run with a fixed arm had that arm's claims signed; the other run had a new claim signed.
    arms = {(job["run"], job["arm"]) for job in carrying if job["arm"] != "fixed"}
    assert arms == {("job-loop-models", "1.5b")}


def test_a_curator_s_verdict_is_listed_without_a_job(site: Path) -> None:
    evidence = _evidence(site)
    (row,) = [row for row in evidence["verdicts"] if row["run"] == "case-studies"]
    assert (row["name"], row["handle"], row["verdict"]) == (
        "wcraas_common-env",
        "env:COTTONTAIL_HOST",
        "order_witness_only",
    )
    assert row["arms"] == {"alone": 3, "pair": 3, "restore": 0, "sham": 3, "transfer": 3}
    assert not any(job["run"] == "case-studies" for job in evidence["jobs"])


def test_a_signed_verdict_that_no_job_claimed_stops_the_build(tmp_path: Path) -> None:
    results = tmp_path / "results"
    shutil.copytree(RESULTS, results)
    run = results / "job-loop-policy4"
    for suffix in ("candidate.json", "verdict.json"):
        (run / "signed" / f"ljson-delete.{suffix}").rename(
            run / "signed" / f"anonapi-factory-sequence.{suffix}"
        )
    with pytest.raises(SiteError, match="no job claimed"):
        build(results, PAGE, tmp_path / "out", commit=None, figures=ASSETS)


def test_every_link_points_at_a_committed_results_file(site: Path) -> None:
    prefix = "https://github.com/professor3333/OrderWitness/blob/main/"
    evidence = _evidence(site)
    for kind in ("verdicts", "jobs", "reproductions"):
        for row in evidence[kind]:
            link = row["link"]
            assert isinstance(link, str)
            assert link.startswith(prefix)
            assert (ROOT / link.removeprefix(prefix)).is_file(), link


def test_a_verdict_whose_signature_does_not_check_stops_the_build(tmp_path: Path) -> None:
    results = tmp_path / "results"
    (results / "signed").mkdir(parents=True)
    shutil.copy(RESULTS / "signed" / "verifier.pub", results / "signed")
    name = "parse_it-claim-TEST_ENV"
    shutil.copy(RESULTS / "signed" / f"{name}.candidate.json", results / "signed")
    document = json.loads((RESULTS / "signed" / f"{name}.verdict.json").read_text())
    document["statement"]["issued_at"] = "2026-12-31T00:00:00Z"
    (results / "signed" / f"{name}.verdict.json").write_text(json.dumps(document))
    with pytest.raises(SiteError, match="signature"):
        verdicts(results)


def _record(folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    record = {"reproduced": 1, "bundles": [{}], "hosted_run": {"commit": "0" * 40, "run": "r"}}
    (folder / f"{name}.json").write_text(json.dumps(record))


def test_reproductions_are_listed_by_date_then_by_the_day_s_number(tmp_path: Path) -> None:
    names = [
        "2026-12-08-github-hosted",
        "2026-12-07-github-hosted-3",
        "2026-12-07-github-hosted",
        "2026-12-06-development-machine",
        "2026-12-07-github-hosted-2",
    ]
    for name in names:
        _record(tmp_path / "reproduction", name)
    assert [row["record"] for row in reproductions(tmp_path)] == [
        "2026-12-06-development-machine",
        "2026-12-07-github-hosted",
        "2026-12-07-github-hosted-2",
        "2026-12-07-github-hosted-3",
        "2026-12-08-github-hosted",
    ]


def test_a_reproduction_record_without_a_dated_name_stops_the_build(tmp_path: Path) -> None:
    _record(tmp_path / "reproduction", "latest")
    with pytest.raises(SiteError, match="DATE-WHERE"):
        reproductions(tmp_path)


def test_the_command_exits_1_without_results(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--results", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert capsys.readouterr().err.startswith("site: ")


def test_the_page_loads_nothing_from_another_host() -> None:
    # the folder's guide sits beside the page and is not published
    assert sorted(path.name for path in PAGE.iterdir()) == sorted((*PAGE_FILES, "README.md"))
    html = (PAGE / "index.html").read_text()
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
    assert policy is not None
    assert "default-src 'none'" in policy.group(1)
    for directive in ("script-src", "style-src", "img-src", "connect-src"):
        assert f"{directive} 'self';" in policy.group(1)
    assert not re.search(r'<(?:script|link|img)[^>]+(?:src|href)="(?:https?:)?//', html)
    script = (PAGE / "app.js").read_text()
    assert re.findall(r'fetch\("([^"]+)"', script) == ["data/evidence.json"]
    assert "innerHTML" not in script


def test_the_built_site_holds_the_page_its_figures_and_its_data_only(site: Path) -> None:
    published = sorted(
        path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()
    )
    assert published == sorted((*PAGE_FILES, *FIGURES, "data/evidence.json", "data/meta.json"))


def test_the_overview_shows_the_readme_s_own_figures(site: Path) -> None:
    script = (PAGE / "app.js").read_text()
    workflow = (ROOT / ".github" / "workflows" / "site.yml").read_text()
    watched = re.findall(r'^      - "([^"]+)"$', workflow, re.MULTILINE)
    for name in FIGURES:
        assert (site / name).read_bytes() == (ASSETS / name).read_bytes()
        assert f'"{name}"' in script
        assert any(fnmatch(f"docs/assets/{name}", pattern) for pattern in watched), name
