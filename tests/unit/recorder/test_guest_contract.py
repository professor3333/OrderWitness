"""The in-guest recorder must load under old project interpreters with no extra packages."""

import ast
import sys

from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE

SOURCE = (GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py").read_text()
TREE = ast.parse(SOURCE)


def imported_top_level_modules() -> set[str]:
    names: set[str] = set()
    for node in ast.walk(TREE):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports would tie the guest to a package"
            assert node.module is not None
            names.add(node.module.split(".")[0])
    return names


def test_imports_only_the_standard_library_and_pytest() -> None:
    third_party = imported_top_level_modules() - set(sys.stdlib_module_names)
    assert third_party == {"pytest"}


def test_parses_with_python_3_6_grammar() -> None:
    ast.parse(SOURCE, feature_version=(3, 6))


def test_has_no_postponed_annotations_import() -> None:
    assert "__future__" not in imported_top_level_modules()


def test_guest_directory_exposes_only_the_plugin() -> None:
    modules = {p.name for p in GUEST_PLUGIN_DIR.iterdir() if p.suffix == ".py" or p.is_dir()}
    assert modules - {"__pycache__"} == {f"{PLUGIN_MODULE}.py"}


def guest_constant(name: str) -> object:
    """A module-level constant of the recorder, read from its source without importing it."""
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"the recorder defines no {name}")


def test_the_guest_withholds_the_same_credential_names_as_the_controller() -> None:
    from orderwitness.models import incident

    assert guest_constant("_CREDENTIAL_HINTS") == incident._CREDENTIAL_HINTS


def test_the_guest_reports_at_most_as_many_names_as_the_controller_accepts() -> None:
    from orderwitness.recorder.events import MAX_OBSERVED_NAMES

    assert guest_constant("_MAX_REPORTED") == MAX_OBSERVED_NAMES
