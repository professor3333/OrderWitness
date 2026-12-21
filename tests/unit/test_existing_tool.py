"""The existing tool of the comparison: detect-test-pollution, pinned and run once (ADR 0025)."""

import hashlib
import importlib.util
import io
import json
import re
import tomllib
import zipfile
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.existing_tool import (
    ENTRY,
    PINS,
    TESTIDS,
    ToolError,
    ToolOutcome,
    ToolPin,
    check_module,
    module_from_wheel,
    pin_for,
    read_output,
    run_tool,
)
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox.process import Execution

REPO = Path(__file__).resolve().parents[2]
POLLUTER = "test_settings.py::test_enables_feature_flag"
UNRELATED = "test_settings.py::test_unrelated_arithmetic"
VICTIM = "test_settings.py::test_feature_flag_defaults_off"

# What 1.2.0 printed on the env_polluter fixture.
FOUND = """discovering all tests...
-> pre-discovered 3 tests!
ensuring test passes by itself...
-> OK!
ensuring test fails with test group...
-> OK!
running step 1:
- 2 tests remaining (about 1 steps)
double checking we found it...
-> the polluting test is: test_settings.py::test_enables_feature_flag
"""
ORDER_PASSES = """discovering all tests...
-> pre-discovered 2 tests!
ensuring test passes by itself...
-> OK!
ensuring test fails with test group...
-> expected failure -- but it passed?
"""


def incident(python: str = "3.8") -> IncidentManifest:
    """The env_polluter fixture's order, on a guest Python of the given version."""
    manifest = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {"python_version": python, "pytest_version": "6.2.5", "hash_seed": "0"},
        "order": [POLLUTER, UNRELATED, VICTIM],
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": "test_settings.py:16",
        },
    }
    return IncidentManifest.model_validate_json(json.dumps(manifest))


def ran(output: str, exit_code: int | None = 0, *, timed_out: bool = False) -> Execution:
    return Execution(
        exit_code=exit_code,
        timed_out=timed_out,
        wall_ms=1234,
        output_tail=output,
        output_truncated=False,
    )


@pytest.mark.parametrize(
    ("python", "version"),
    [("3.12", "1.2.0"), ("3.8", "1.2.0"), ("3.8.10", "1.2.0"), ("3.7", "1.1.1"), ("3.6", None)],
)
def test_a_guest_gets_the_newest_release_that_declares_its_python(
    python: str, version: str | None
) -> None:
    pin = pin_for(python)
    assert (pin.version if pin else None) == version


def test_the_release_the_tests_install_is_the_pinned_one() -> None:
    lock = tomllib.loads((REPO / "uv.lock").read_text())
    (package,) = [p for p in lock["package"] if p["name"] == "detect-test-pollution"]
    (wheel,) = package["wheels"]
    newest = PINS[0]
    assert (package["version"], wheel["url"], wheel["hash"]) == (
        newest.version,
        newest.url,
        f"sha256:{newest.sha256}",
    )
    check_module(installed(), newest)


def test_the_entry_runs_what_the_installed_script_runs() -> None:
    lock = tomllib.loads((REPO / "pyproject.toml").read_text())
    assert "detect-test-pollution==1.2.0" in lock["dependency-groups"]["dev"]
    assert "from detect_test_pollution import main" in ENTRY


def installed() -> bytes:
    """The module of the release the tests install, read without importing it."""
    spec = importlib.util.find_spec("detect_test_pollution")
    assert spec is not None
    assert spec.origin is not None
    return Path(spec.origin).read_bytes()


def fake_wheel(tmp_path: Path, module: bytes) -> tuple[Path, ToolPin]:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as wheel:
        wheel.writestr("detect_test_pollution.py", module)
    path = tmp_path / "tool.whl"
    path.write_bytes(buffer.getvalue())
    pin = ToolPin(
        version="0",
        wheel=path.name,
        url="https://example.invalid/tool.whl",
        sha256=hashlib.sha256(buffer.getvalue()).hexdigest(),
        module_sha256=hashlib.sha256(module).hexdigest(),
        python=(3, 8),
    )
    return path, pin


def test_a_wheel_gives_its_module_only_when_its_digest_is_the_pinned_one(tmp_path: Path) -> None:
    path, pin = fake_wheel(tmp_path, b"print('tool')\n")
    assert module_from_wheel(path, pin) == b"print('tool')\n"
    path.write_bytes(path.read_bytes() + b"\0")
    with pytest.raises(ToolError, match="not the pinned"):
        module_from_wheel(path, pin)
    with pytest.raises(ToolError, match="cannot read"):
        module_from_wheel(tmp_path / "missing.whl", pin)


def test_a_module_other_than_the_pinned_one_is_refused() -> None:
    with pytest.raises(ToolError, match=PINS[0].version):
        check_module(b"print('not the tool')\n", PINS[0])


def test_a_named_polluter_is_found_and_every_pytest_the_tool_started_is_counted() -> None:
    read = read_output(ran(FOUND), incident())
    assert (read.outcome, read.polluter, read.pytest_runs, read.error) == (
        ToolOutcome.FOUND,
        POLLUTER,
        4,
        None,
    )
    assert read.progress == tuple(FOUND.splitlines())


def test_the_ways_the_tool_stops_without_a_polluter() -> None:
    passes = read_output(ran(ORDER_PASSES, 1), incident())
    assert (passes.outcome, passes.pytest_runs) == (ToolOutcome.ORDER_PASSES, 2)
    alone = "ensuring test passes by itself...\n-> test failed! (output printed above)\n"
    assert read_output(ran(alone, 1), incident()).outcome is ToolOutcome.FAILS_ALONE
    cut = read_output(ran(FOUND.split("running step")[0], None, timed_out=True), incident())
    assert (cut.outcome, cut.pytest_runs, cut.polluter) == (ToolOutcome.TIMED_OUT, 2, None)


def test_an_error_of_the_tool_is_kept_by_its_type_and_the_project_output_is_dropped() -> None:
    crash = (
        FOUND.split("-> the polluting")[0]
        + "Traceback (most recent call last):\n"
        + '  File "/ow/in/detect_test_pollution.py", line 243, in _bisect\n'
        + "    raise AssertionError('unreachable? unexpected pass? report a bug?')\n"
        + "AssertionError: unreachable? unexpected pass? report a bug?\n"
        + "printed by a test: password=hunter2\n"
    )
    read = read_output(ran(crash, 1), incident())
    assert (read.outcome, read.error, read.polluter) == (
        ToolOutcome.BROKE,
        "AssertionError",
        None,
    )
    assert not [line for line in read.progress if "hunter2" in line or "File" in line]


def test_a_polluter_outside_the_order_is_not_a_finding() -> None:
    elsewhere = FOUND.replace(POLLUTER, "test_settings.py::test_not_in_the_order")
    assert read_output(ran(elsewhere), incident()).outcome is ToolOutcome.BROKE


class Host:
    python = "python3"

    def __init__(self, output: str) -> None:
        self.output = output
        self.calls: list[tuple[dict[str, bytes], list[str], float]] = []

    def image_id(self) -> str:
        return "sha256:" + "a" * 64

    def run_tool(
        self, project: Path, files: dict[str, bytes], argv: list[str], *, timeout_s: float
    ) -> Execution:
        self.calls.append((files, argv, timeout_s))
        return ran(self.output)


def test_the_tool_gets_the_captured_order_and_the_victim_as_documented(tmp_path: Path) -> None:
    code = installed()
    host = Host(FOUND)
    run_tool(host, tmp_path, incident(), lambda pin: code, time_limit_s=9.0)
    ((files, argv, limit),) = host.calls
    assert files[TESTIDS] == f"{POLLUTER}\n{UNRELATED}\n{VICTIM}\n".encode()
    assert argv == [
        "python3",
        "-c",
        ENTRY,
        "--failing-test",
        VICTIM,
        "--testids-file",
        f"/ow/in/{TESTIDS}",
    ]
    assert limit == 9.0
    assert files["detect_test_pollution.py"] == code


def test_nothing_runs_when_the_module_is_not_the_pinned_one(tmp_path: Path) -> None:
    host = Host(FOUND)
    with pytest.raises(ToolError):
        run_tool(host, tmp_path, incident(), lambda pin: b"print('not the tool')\n")
    assert not host.calls


def test_the_pinned_module_runs_and_the_report_holds_no_project_output(tmp_path: Path) -> None:
    code = installed()
    host = Host(FOUND + "printed by a test: password=hunter2\n")
    report = run_tool(host, tmp_path, incident(), lambda pin: code)
    assert (report.outcome, report.polluter, report.version, report.pytest_runs) == (
        ToolOutcome.FOUND,
        POLLUTER,
        "1.2.0",
        4,
    )
    assert "hunter2" not in report.model_dump_json()
    assert report.incident == incident().digest()


def test_a_guest_too_old_for_any_release_is_reported_and_nothing_runs(tmp_path: Path) -> None:
    host = Host(FOUND)
    report = run_tool(host, tmp_path, incident("3.6"), lambda pin: pytest.fail("not needed"))
    assert (report.outcome, report.version, report.pytest_runs) == (
        ToolOutcome.NOT_COMPATIBLE,
        None,
        0,
    )
    assert not host.calls


def write(tmp_path: Path, manifest: IncidentManifest) -> Path:
    path = tmp_path / "incident.json"
    path.write_text(manifest.model_dump_json())
    return path


def test_the_command_reports_a_guest_too_old_without_an_engine(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "report.json"
    args = ["existing-tool", "--project", str(tmp_path), "--container", "none:none"]
    args += ["--incident", str(write(tmp_path, incident("3.6"))), "--wheels", str(tmp_path)]
    assert main([*args, "--json", str(out)]) == 1
    assert "was not run: no release declares Python 3.6" in capsys.readouterr().out
    assert json.loads(out.read_text())["outcome"] == "not_compatible"


def test_the_command_refuses_a_missing_or_altered_wheel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["existing-tool", "--project", str(tmp_path), "--container", "none:none"]
    args += ["--incident", str(write(tmp_path, incident())), "--wheels", str(tmp_path)]
    assert main(args) == 2
    assert re.search(r"cannot read .*detect_test_pollution-1\.2\.0", capsys.readouterr().err)
    (tmp_path / PINS[0].wheel).write_bytes(b"not a wheel")
    assert main(args) == 2
    assert "not the pinned" in capsys.readouterr().err
