import json

import pytest
from pydantic import ValidationError

from orderwitness.models.incident import RunnerConfig


def config(*roots: str) -> RunnerConfig:
    return RunnerConfig(python_version="3.8", pytest_version="7.0.1", source_roots=roots)


def test_no_source_roots_are_never_serialized_so_earlier_digests_stay_valid() -> None:
    assert "source_roots" not in config().model_dump(mode="json")
    assert "source_roots" not in json.loads(config().model_dump_json())


def test_a_bare_command_line_is_serialized_only_when_asked_for() -> None:
    assert "bare_command_line" not in config().model_dump(mode="json")
    bare = config().model_copy(update={"bare_command_line": True})
    assert json.loads(bare.model_dump_json())["bare_command_line"] is True
    assert RunnerConfig.model_validate_json(bare.model_dump_json()) == bare


def test_source_roots_keep_their_order_and_round_trip() -> None:
    declared = config("src", "libs/core")
    assert json.loads(declared.model_dump_json())["source_roots"] == ["src", "libs/core"]
    assert RunnerConfig.model_validate_json(declared.model_dump_json()) == declared


@pytest.mark.parametrize(
    "bad",
    ["", ".", "/src", "src/", "../src", "src/../..", "a//b", "src:/ow/out", "src\n", "s" * 256],
)
def test_a_root_must_be_one_plain_path_inside_the_project(bad: str) -> None:
    with pytest.raises(ValidationError):
        config(bad)


def test_roots_do_not_repeat_and_are_bounded() -> None:
    with pytest.raises(ValidationError, match="must not repeat"):
        config("src", "src")
    with pytest.raises(ValidationError, match="at most 8"):
        config(*(f"packages/p{n}" for n in range(9)))
