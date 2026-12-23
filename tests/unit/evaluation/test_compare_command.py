from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.evaluation.paired import Comparison, Decision, Outcome, Outcomes
from tests.unit.evaluation.test_paired import SUPPORTED, WITNESS, pairs, row

SETTINGS = ["--treatment=t", "--control=c", "--margin=0.1", "--seed=3", "--resamples=500"]


def table(path: Path, outcomes: list[Outcome]) -> Path:
    path.write_text(Outcomes(schema_version=1, outcomes=tuple(outcomes)).model_dump_json())
    return path


def test_compare_prints_the_comparison_and_writes_it_as_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    outcomes = table(tmp_path / "outcomes.json", pairs((SUPPORTED, WITNESS), (WITNESS, WITNESS)))
    out = tmp_path / "comparison.json"
    assert main(["compare", f"--outcomes={outcomes}", *SETTINGS, f"--json={out}"]) == 0
    printed = capsys.readouterr().out
    assert "paired comparison: t against c, on 2 positives from 2 repositories" in printed
    assert "over 500 resamples of repositories (seed 3)" in printed
    written = Comparison.model_validate_json(out.read_text())
    assert written.difference == 0.5
    assert written.decision is Decision.INCONCLUSIVE
    assert (written.seed, written.resamples, written.margin) == (3, 500, 0.1)


def test_the_same_table_and_settings_give_the_same_comparison(tmp_path: Path) -> None:
    outcomes = table(tmp_path / "outcomes.json", pairs(*[(SUPPORTED, WITNESS)] * 5))
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    for out in (first, second):
        assert main(["compare", f"--outcomes={outcomes}", *SETTINGS, f"--json={out}"]) == 0
    assert first.read_bytes() == second.read_bytes()


def test_a_positive_without_both_arms_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    outcomes = table(tmp_path / "outcomes.json", [row("i0", "t", SUPPORTED)])
    assert main(["compare", f"--outcomes={outcomes}", *SETTINGS]) == 2
    assert "ow compare: i0 has no outcome for c" in capsys.readouterr().err


def test_a_malformed_table_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outcomes = tmp_path / "outcomes.json"
    outcomes.write_text('{"schema_version": 1, "outcomes": [{"incident": "i0"}]}')
    assert main(["compare", f"--outcomes={outcomes}", *SETTINGS]) == 2
    assert "invalid table of outcomes" in capsys.readouterr().err


def test_the_margin_and_the_seed_must_be_given(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["compare", "--outcomes=x.json", "--treatment=t", "--control=c"])
    assert "--margin" in capsys.readouterr().err
