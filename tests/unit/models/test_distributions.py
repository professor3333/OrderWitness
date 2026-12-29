"""The project's own packages an incident names: a name and a version each, nothing else."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.models.incident import RunnerConfig
from orderwitness.sandbox.command import write_distributions


def config(*distributions: str) -> RunnerConfig:
    return RunnerConfig(python_version="3.8", pytest_version="7.0.1", distributions=distributions)


def test_none_are_never_serialized_so_earlier_digests_stay_valid() -> None:
    assert "distributions" not in config().model_dump(mode="json")


def test_they_round_trip() -> None:
    declared = config("h5nav==0.1.6", "my-plugin==2.0.dev3+g1a2b3c")
    assert json.loads(declared.model_dump_json())["distributions"][0] == "h5nav==0.1.6"
    assert RunnerConfig.model_validate_json(declared.model_dump_json()) == declared


@pytest.mark.parametrize(
    "bad",
    ["", "h5nav", "h5nav==", "==1.0", "h5nav>=1.0", "../x==1.0", "a/b==1.0", "x==1/0", "x==1.0\n"],
)
def test_each_is_one_plain_name_and_version(bad: str) -> None:
    with pytest.raises(ValidationError):
        config(bad)


def test_a_name_has_one_version_however_it_is_spelled_and_there_is_a_bound() -> None:
    with pytest.raises(ValidationError, match="must not repeat"):
        config("my-plugin==1.0", "My_Plugin==2.0")
    with pytest.raises(ValidationError, match="at most 64"):
        config(*(f"p{n}==1.0" for n in range(65)))


def test_the_metadata_holds_a_name_and_a_version_and_no_entry_points(tmp_path: Path) -> None:
    write_distributions(tmp_path, ["my-plugin==2.0"])
    (written,) = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert written.relative_to(tmp_path).as_posix() == "my_plugin-2.0.dist-info/METADATA"
    assert written.read_text() == "Metadata-Version: 2.1\nName: my-plugin\nVersion: 2.0\n"
