"""detect-test-pollution, the existing tool of the paired comparison (ADR 0025).

The tool is run as its documentation says, ``detect-test-pollution --failing-test V
--testids-file FILE``, with the incident's captured order as the file. It bisects that
order by halves inside one container, starting a pytest for each step, and names one
earlier test. It does not look for state, and it takes any failure of the victim for the
target failure, so its answer is only a candidate pair: ``ow witness`` checks it like any
other.

The tool's own code is never committed or published. A run reads the wheel the pin names
and checks its digest and its module's; a report holds only the tool's own progress lines,
never the output of the project's tests.
"""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, Literal, Protocol

from orderwitness.models.base import StrictModel
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox.container import INPUT_DIR
from orderwitness.sandbox.process import Execution

NAME: Final = "detect-test-pollution"
MODULE = "detect_test_pollution"
TIME_LIMIT_S = 360.0
"""The whole tool run may take as long as the other arms' 24 replays of 15 s each."""
ENTRY = "import sys; from detect_test_pollution import main; sys.exit(main())"
"""What the installed ``detect-test-pollution`` script runs. ``python -m`` would differ:
the tool names its own module as a pytest plugin, and under ``-m`` that is ``__main__``."""
TESTIDS = "testids.txt"


@dataclass(frozen=True)
class ToolPin:
    """One release, as PyPI published it."""

    version: str
    wheel: str
    url: str
    sha256: str
    """Of the wheel file."""
    module_sha256: str
    """Of the one module in the wheel, which is all that runs."""
    python: tuple[int, int]
    """The oldest Python the release declares."""


PINS = (
    ToolPin(
        version="1.2.0",
        wheel="detect_test_pollution-1.2.0-py2.py3-none-any.whl",
        url="https://files.pythonhosted.org/packages/5e/a4/696c220231ee35466269c93f51f782b889f4dde73fc6f1d105e89a1c135e/detect_test_pollution-1.2.0-py2.py3-none-any.whl",
        sha256="96095425dadf95d4ceabd585659ccc3197e88dfb1efb02a8479b27d8ad1a3afb",
        module_sha256="1496db8693ff1f49b01c58c6ec68f01f35e1ca97f7185c174a8deca1778e6e94",
        python=(3, 8),
    ),
    ToolPin(
        version="1.1.1",
        wheel="detect_test_pollution-1.1.1-py2.py3-none-any.whl",
        url="https://files.pythonhosted.org/packages/e6/aa/76668aa85cb7d811eca9cc9c70abf88dea068782b3602eb58dbe87f51c9d/detect_test_pollution-1.1.1-py2.py3-none-any.whl",
        sha256="055a0af7102b06fd7f1d65fa2319199ad97c86d6e6c426c7508141fc82786180",
        module_sha256="d5d45c6798ba6cca0a679f956f2ce1800e944568056d5df6d4be52259edb5f23",
        python=(3, 7),
    ),
)
"""Newest first. A guest gets the newest release that declares its Python."""


def pin_for(python_version: str) -> ToolPin | None:
    """The release to run for a guest Python such as ``3.8``; None when none declares it."""
    major, minor = (int(part) for part in python_version.split(".")[:2])
    return next((pin for pin in PINS if pin.python <= (major, minor)), None)


class ToolError(RuntimeError):
    """The tool could not be prepared: a missing or altered wheel. Nothing ran."""


def module_from_wheel(path: Path, pin: ToolPin) -> bytes:
    """The tool's one module, from the pinned wheel, after checking the wheel's digest."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ToolError(f"cannot read {path}: {error}") from error
    digest = hashlib.sha256(data).hexdigest()
    if digest != pin.sha256:
        raise ToolError(f"{path.name} has digest {digest}, not the pinned {pin.sha256}")
    with zipfile.ZipFile(io.BytesIO(data)) as wheel:
        return wheel.read(f"{MODULE}.py")


def check_module(module: bytes, pin: ToolPin) -> None:
    """Refuse a module that is not the pinned release's."""
    digest = hashlib.sha256(module).hexdigest()
    if digest != pin.module_sha256:
        raise ToolError(f"the module has digest {digest}, not {pin.version}'s {pin.module_sha256}")


class ToolOutcome(StrEnum):
    FOUND = "found"
    """The tool named a polluter, and its own check of that pair failed the victim."""
    FAILS_ALONE = "fails_alone"
    """The tool saw the victim fail when run alone, and stopped."""
    ORDER_PASSES = "order_passes"
    """The tool saw the victim pass after the whole order, and stopped."""
    BROKE = "broke"
    """The tool ended with an error of its own, such as a pair that no longer failed."""
    TIMED_OUT = "timed_out"
    """The run reached the time limit."""
    NOT_COMPATIBLE = "not_compatible"
    """No release declares the guest's Python, so the tool was not run."""


_FOUND = re.compile(r"^-> the polluting test is: (.+)$")
_PROGRESS = re.compile(
    r"^(discovering all tests\.\.\.|-> pre-discovered \d+ tests!|ensuring test passes by itself"
    r"\.\.\.|ensuring test fails with test group\.\.\.|running step \d+:|- \d+ tests remaining "
    r"\(about \d+ steps\)|double checking we found it\.\.\.|-> OK!|-> test failed! \(output "
    r"printed above\)|-> expected failure -- but it passed\?|-> failing test was not part of "
    r"discovered tests!|-> the polluting test is: .+)$"
)
_RUNS = re.compile(
    r"^(ensuring test passes by itself|ensuring test fails with test group|running step \d+:"
    r"|double checking we found it)"
)
_ERROR = re.compile(r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception))(?::|$)")


class ToolReport(StrictModel):
    """What one run of the tool said about one incident."""

    schema_version: Literal[1] = 1
    tool: Literal["detect-test-pollution"] = NAME
    version: str | None
    wheel_sha256: str | None
    incident: str
    """The digest of the incident manifest."""
    victim: str
    python_version: str
    image: str | None
    outcome: ToolOutcome
    polluter: str | None = None
    error: str | None = None
    """The type of the error the tool ended with, if it broke; never its message."""
    pytest_runs: int
    """How many times the tool started pytest, counted from its own progress lines."""
    wall_ms: int
    exit_code: int | None
    progress: tuple[str, ...]
    """The tool's own progress lines, in order. Nothing the project printed."""
    truncated: bool = False
    """Whether the output was longer than the runner keeps, so early lines may be missing."""


@dataclass(frozen=True)
class Reading:
    """What one run of the tool printed that a report may hold."""

    outcome: ToolOutcome
    polluter: str | None
    error: str | None
    pytest_runs: int
    progress: tuple[str, ...]


def read_output(execution: Execution, incident: IncidentManifest) -> Reading:
    """The outcome, polluter, error type, pytest runs and progress lines of one tool run."""
    lines = [line.strip() for line in execution.output_tail.splitlines()]
    progress = tuple(line for line in lines if _PROGRESS.match(line))
    runs = sum(1 for line in progress if _RUNS.match(line))
    named = [match[1] for line in progress if (match := _FOUND.match(line))]
    polluter = named[-1] if named else None
    errors = [match[1] for line in lines if (match := _ERROR.match(line))]
    outcome = ToolOutcome.BROKE
    if execution.timed_out:
        outcome = ToolOutcome.TIMED_OUT
    elif execution.exit_code == 0 and polluter in incident.predecessors:
        outcome = ToolOutcome.FOUND
    elif "-> test failed! (output printed above)" in progress:
        outcome = ToolOutcome.FAILS_ALONE
    elif "-> expected failure -- but it passed?" in progress:
        outcome = ToolOutcome.ORDER_PASSES
    return Reading(
        outcome=outcome,
        polluter=polluter if outcome is ToolOutcome.FOUND else None,
        error=errors[-1] if outcome is ToolOutcome.BROKE and errors else None,
        pytest_runs=runs,
        progress=progress,
    )


class ToolHost(Protocol):
    """A runner that can run the tool in its boundary; a ``ContainerRunner`` is one."""

    @property
    def python(self) -> str: ...

    def image_id(self) -> str: ...

    def run_tool(
        self, project: Path, files: dict[str, bytes], argv: list[str], *, timeout_s: float
    ) -> Execution: ...


def run_tool(
    host: ToolHost,
    project: Path,
    incident: IncidentManifest,
    module: Callable[[ToolPin], bytes],
    *,
    time_limit_s: float = TIME_LIMIT_S,
) -> ToolReport:
    """Run the pinned release for the incident's Python on its captured order, once.

    ``module`` gives the code of a release, such as ``module_from_wheel``; it is checked
    against the pin before anything runs.
    """
    pin = pin_for(incident.runner.python_version)
    common = {
        "incident": incident.digest(),
        "victim": incident.victim,
        "python_version": incident.runner.python_version,
    }
    if pin is None:
        return ToolReport.model_validate(
            {
                "version": None,
                "wheel_sha256": None,
                "image": None,
                "outcome": ToolOutcome.NOT_COMPATIBLE,
                "pytest_runs": 0,
                "wall_ms": 0,
                "exit_code": None,
                "progress": (),
                **common,
            }
        )
    code = module(pin)
    check_module(code, pin)
    order = "".join(f"{nodeid}\n" for nodeid in incident.order)
    argv = [
        host.python,
        "-c",
        ENTRY,
        "--failing-test",
        incident.victim,
        "--testids-file",
        f"{INPUT_DIR}/{TESTIDS}",
    ]
    image = host.image_id()
    files = {f"{MODULE}.py": code, TESTIDS: order.encode()}
    execution = host.run_tool(project, files, argv, timeout_s=time_limit_s)
    reading = read_output(execution, incident)
    return ToolReport.model_validate(
        {
            "outcome": reading.outcome,
            "polluter": reading.polluter,
            "error": reading.error,
            "pytest_runs": reading.pytest_runs,
            "progress": reading.progress,
            "version": pin.version,
            "wheel_sha256": pin.sha256,
            "image": image,
            "wall_ms": execution.wall_ms,
            "exit_code": execution.exit_code,
            "truncated": execution.output_truncated,
            **common,
        }
    )
