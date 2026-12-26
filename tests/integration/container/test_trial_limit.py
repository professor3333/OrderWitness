import argparse
import ast
from collections.abc import Callable
from pathlib import Path

import pytest

import orderwitness
from orderwitness import cli
from orderwitness.curation import cli as curation_cli
from orderwitness.verifier import cli as verifier_cli
from tests.integration.container.conftest import RUNNER_BUILDERS, TEST_TRIAL_LIMIT_S

SOURCE = Path(orderwitness.__file__).parent


def _builds_a_container_runner(path: Path) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "ContainerRunner"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    )


def test_every_module_that_builds_a_container_runner_gets_the_test_limit() -> None:
    builders = {
        ".".join(("orderwitness", *path.relative_to(SOURCE).with_suffix("").parts))
        for path in SOURCE.rglob("*.py")
        if path != SOURCE / "sandbox" / "container.py" and _builds_a_container_runner(path)
    }
    assert builders == {module.__name__ for module in RUNNER_BUILDERS}


@pytest.mark.parametrize(
    "build", [cli.build_parser, verifier_cli.build_parser, curation_cli.build_parser]
)
def test_every_timeout_option_defaults_to_the_test_limit(
    build: Callable[[], argparse.ArgumentParser],
) -> None:
    commands = [
        action for action in build()._actions if isinstance(action, argparse._SubParsersAction)
    ]
    for name, command in commands[0].choices.items():
        for action in command._actions:
            if "--timeout" in action.option_strings:
                assert action.default == TEST_TRIAL_LIMIT_S, name
