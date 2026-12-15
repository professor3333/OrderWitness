import ast
from pathlib import Path

import orderwitness
from tests.integration.container.conftest import RUNNER_BUILDERS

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
