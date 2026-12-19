import json
from pathlib import Path

import pytest

from orderwitness.curation.cli import main
from tests.unit.curation.test_ipflakies import ROWS, write


@pytest.fixture
def drawn(tmp_path: Path) -> Path:
    path, md5 = write(tmp_path, ROWS)
    out = tmp_path / "sample.json"
    args = ["sample", f"--csv={path}", f"--expected-md5={md5}", "--seed=7", f"--out={out}"]
    assert main(args) == 0
    return out


def test_sample_writes_the_order_and_reports_exclusions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path, md5 = write(tmp_path, ROWS)
    out = tmp_path / "sample.json"
    args = ["sample", f"--csv={path}", f"--expected-md5={md5}", "--seed=7", f"--out={out}"]
    assert main(args) == 0
    printed = capsys.readouterr().out
    assert "10 rows, 7 filtered, 5 victims in 3 repositories" in printed
    assert "excluded https://github.com/owner/gamma" in printed
    assert len(json.loads(out.read_text())["order"]) == 2


def test_record_and_summary_report_the_yield(
    drawn: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "records.jsonl"
    base = ["record", f"--sample={drawn}", f"--ledger={ledger}"]
    assert main([*base, "--position=0", "--status=build_failed", "--reason=no wheel"]) == 0
    assert main([*base, "--position=0", "--status=pair_passes", "--reason=dup"]) == 2
    assert "no gaps" in capsys.readouterr().err
    assert main([*base, "--position=1", "--status=duplicate", "--reason=again"]) == 2
    assert "names an earlier position" in capsys.readouterr().err
    assert (
        main([*base, "--position=1", "--status=duplicate", "--duplicate-of=0", "--reason=x"]) == 2
    )
    assert "repeats no earlier position" in capsys.readouterr().err
    order = json.loads(drawn.read_text())["order"]
    victim = order[1]["pairs"][0]
    pair = [victim["victim"], victim["polluters"][0], "reproduced", "confirmed 3/3"]
    args = [*base, "--position=1", "--status=reproduced", "--reason=ok", "--pair", *pair]
    assert main([*args, "--python-version=3.8", "--date=2026-12-06"]) == 0
    capsys.readouterr()
    assert main(["summary", f"--sample={drawn}", f"--ledger={ledger}"]) == 0
    out = capsys.readouterr().out
    assert "screened 2 of 2 sampled repositories (2 positions)" in out
    assert "yield: 1 of 2 screened repositories reproduced" in out


def test_survey_prints_json_and_inputs_are_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "setup.py").write_text(
        "from setuptools import setup\nsetup(python_requires='>=3.6')\n"
    )
    assert main(["survey", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["python_requires"] == [">=3.6"]
    assert main(["survey", str(tmp_path / "absent")]) == 2
    altered = tmp_path / "Minimized.csv"
    altered.write_text("x\n")
    assert main(["sample", f"--csv={altered}", "--seed=1", f"--out={tmp_path / 's.json'}"]) == 2
    assert "has MD5" in capsys.readouterr().err


def test_a_control_names_a_polluter_exactly_when_its_kind_needs_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = [
        "control",
        f"--project={tmp_path}",
        "--container=never-run",
        "--repository=https://example.invalid/fixtures/project",
        f"--revision={'0' * 40}",
        "--python-version=3.12",
        "--pytest-version=9.2.0",
        "--victim=t.py::test_v",
        f"--out={tmp_path / 'control.json'}",
    ]
    for wrong in (
        ["--kind=order_passes"],
        ["--kind=other_signature"],
        ["--kind=fails_alone", "--polluter=t.py::test_p"],
    ):
        assert main([*args, *wrong]) == 2
        assert "--polluter is needed for every kind except" in capsys.readouterr().err
    assert not (tmp_path / "control.json").exists()
