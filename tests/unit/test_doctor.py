"""``ow doctor``'s checks, with stand-ins for the engine, the canary and the machine (ADR 0048)."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from orderwitness import doctor
from orderwitness.cli import main
from orderwitness.providers.pins import LocalModelPin
from orderwitness.sandbox import seccomp
from orderwitness.sandbox.container import ContainerRunnerError

OK, WARN, FAIL = doctor.Outcome.OK, doctor.Outcome.WARN, doctor.Outcome.FAIL
BUILD = "b11960-8642541b2"
LLAMA_VERSION = "version: 0.8.0 (build 11960, commit 8642541b2)\nbuilt with AppleClang for arm64"


class Engine:
    """Answers ``docker version``, ``docker info`` and ``llama-server --version`` as told."""

    def __init__(
        self,
        version: tuple[int, str] = (0, "29.8.2"),
        options: tuple[int, str] = (0, '["name=seccomp,profile=builtin","name=cgroupns"]'),
        llama: tuple[int, str] = (0, LLAMA_VERSION),
    ) -> None:
        self.answers = {"version": version, "info": options, "--version": llama}
        self.asked: list[str] = []

    def __call__(self, argv: Sequence[str], timeout_s: float) -> tuple[int, str]:
        self.asked.append(argv[1])
        return self.answers[argv[1]]


def by_name(checks: Sequence[doctor.Check]) -> dict[str, doctor.Check]:
    return {check.name: check for check in checks}


def test_an_engine_that_answers_and_applies_seccomp_but_runs_as_root_is_a_warning() -> None:
    checks, answered = doctor.engine("docker", Engine())
    assert answered
    found = by_name(checks)
    assert found["engine"].outcome is OK
    assert found["engine"].detail == "server 29.8.2"
    assert found["engine seccomp"].outcome is OK
    assert found["engine rootless"].outcome is WARN


def test_a_rootless_engine_passes_without_a_warning() -> None:
    options = (0, '["name=seccomp,profile=builtin","name=rootless","name=cgroupns"]')
    checks, _ = doctor.engine("docker", Engine(options=options))
    assert {check.outcome for check in checks} == {OK}


def test_an_engine_without_seccomp_fails() -> None:
    checks, _ = doctor.engine("docker", Engine(options=(0, '["name=cgroupns"]')))
    assert by_name(checks)["engine seccomp"].outcome is FAIL


@pytest.mark.parametrize("info", [(1, "permission denied"), (0, "not json"), (0, '{"a": 1}')])
def test_security_options_that_cannot_be_read_fail(info: tuple[int, str]) -> None:
    checks, answered = doctor.engine("docker", Engine(options=info))
    assert answered
    assert by_name(checks)["engine security"].outcome is FAIL


@pytest.mark.parametrize(
    ("version", "detail"),
    [
        ((doctor.TIMED_OUT, ""), "docker version: no answer within 20 s"),
        (
            (doctor.NOT_RUN, "No such file or directory"),
            "docker version: No such file or directory",
        ),
        ((1, ""), "docker version: exit status 1"),
        ((0, ""), "docker version: exit status 0"),
    ],
)
def test_an_engine_that_does_not_answer_fails_and_nothing_else_is_asked(
    version: tuple[int, str], detail: str
) -> None:
    engine = Engine(version=version)
    checks, answered = doctor.engine("docker", engine)
    assert not answered
    assert checks == [doctor.Check(name="engine", outcome=FAIL, detail=detail)]
    assert engine.asked == ["version"]


def test_the_shipped_profile_is_the_pinned_one(tmp_path: Path) -> None:
    assert doctor.profile().outcome is OK
    changed = tmp_path / "guest-seccomp.json"
    changed.write_bytes(seccomp.PROFILE.read_bytes().replace(b"SCMP_ACT_ERRNO", b"SCMP_ACT_LOG", 1))
    assert doctor.profile(changed).outcome is FAIL
    assert "not the profile this build ships" in doctor.profile(changed).detail
    assert doctor.profile(tmp_path / "missing.json").outcome is FAIL


def canary(report: object) -> doctor.Canary:
    def run(image: str) -> bytes:
        return json.dumps(report).encode()

    return run


def test_a_guest_with_every_item_as_the_runner_sets_it_passes() -> None:
    report = {**doctor.expected(), "python": "3.6.15"}
    check = doctor.boundary("img", canary(report))
    assert check.outcome is OK
    assert check.detail == "Python 3.6.15: all 13 items as the runner sets them"


def test_the_expected_limits_are_the_runners() -> None:
    expected = doctor.expected()
    assert expected["pids_max"] == "128"
    assert expected["memory_max"] == str(1536 * 1024 * 1024)
    assert expected["uid"] == expected["gid"] == 10001


@pytest.mark.parametrize(
    ("item", "value"),
    [
        ("uid", 0),
        ("cap_eff", "00000000a80425fb"),
        ("no_new_privs", "0"),
        ("seccomp", "0"),
        ("process_vm_readv", "read"),
        ("root_write", "written"),
        ("project_write", "written"),
        ("tmp_write", "EROFS"),
        ("interfaces", ["eth0", "lo"]),
        ("resolver", "resolved"),
        ("pids_max", "max"),
        ("memory_max", None),
    ],
)
def test_one_item_out_of_place_fails_and_is_named(item: str, value: object) -> None:
    report = {**doctor.expected(), item: value}
    check = doctor.boundary("img", canary(report))
    assert check.outcome is FAIL
    assert check.detail == f"{item} is {value!r}, not {doctor.expected()[item]!r}"


def test_a_canary_that_does_not_report_fails() -> None:
    def broken(image: str) -> bytes:
        raise ContainerRunnerError("image 'img' is not available locally; build it first")

    assert doctor.boundary("img", broken).detail.startswith("the canary did not report: image")
    assert doctor.boundary("img", lambda image: b"{").outcome is FAIL
    assert doctor.boundary("img", canary([1, 2])).outcome is FAIL


@pytest.fixture
def pinned(tmp_path: Path) -> tuple[Path, dict[str, LocalModelPin]]:
    weights = tmp_path / "tiny-q4_k_m.gguf"
    weights.write_bytes(b"GGUF" + bytes(60))
    pin = LocalModelPin(
        name="tiny",
        source="example.invalid/tiny",
        revision="0" * 40,
        file=weights.name,
        quantization="Q4_K_M",
        gguf_sha256=hashlib.sha256(weights.read_bytes()).hexdigest(),
        gguf_bytes=64,
        license="Apache-2.0",
        runtime_build=BUILD,
        chat_template_sha256="1" * 64,
    )
    return weights, {pin.name: pin}


def test_pinned_weights_and_the_pinned_build_pass(
    pinned: tuple[Path, dict[str, LocalModelPin]],
) -> None:
    weights, pins = pinned
    checks = by_name(doctor.weights([weights], "llama-server", Engine(), pins))
    assert checks["weights tiny"].outcome is OK
    assert checks["llama-server"] == doctor.Check(
        name="llama-server", outcome=OK, detail=f"{BUILD} as pinned"
    )


def test_changed_weights_fail_by_size_and_by_digest(
    pinned: tuple[Path, dict[str, LocalModelPin]],
) -> None:
    weights, pins = pinned
    weights.write_bytes(b"GGUF" + bytes(61))
    assert (
        "65 bytes"
        in by_name(doctor.weights([weights], "ls", Engine(), pins))["weights tiny"].detail
    )
    weights.write_bytes(b"GGUF" + bytes(59) + b"x")
    check = by_name(doctor.weights([weights], "ls", Engine(), pins))["weights tiny"]
    assert check.outcome is FAIL
    assert "SHA-256 differs" in check.detail


def test_a_file_no_pin_names_fails_and_asks_no_runtime(tmp_path: Path) -> None:
    engine = Engine()
    checks = doctor.weights([tmp_path / "other.gguf"], "llama-server", engine)
    assert checks == [
        doctor.Check(
            name="weights other.gguf", outcome=FAIL, detail="no pin names a file called other.gguf"
        )
    ]
    assert engine.asked == []


@pytest.mark.parametrize(
    ("llama", "detail"),
    [
        ((0, "version: 0.9.1 (build 12000, commit abcdef012)"), "is b12000-abcdef012"),
        ((doctor.NOT_RUN, "No such file or directory"), "did not name a build"),
        ((0, "llama-server, an unknown build"), "did not name a build"),
    ],
)
def test_another_runtime_build_fails(
    pinned: tuple[Path, dict[str, LocalModelPin]], llama: tuple[int, str], detail: str
) -> None:
    weights, pins = pinned
    check = by_name(doctor.weights([weights], "llama-server", Engine(llama=llama), pins))
    assert check["llama-server"].outcome is FAIL
    assert detail in check["llama-server"].detail
    assert check["llama-server"].detail.endswith(f"the pins need {BUILD}")


def test_a_machine_below_the_blueprints_minimum_is_a_warning() -> None:
    small = by_name(doctor.machine(8 << 30, 10 << 30))
    assert small["memory"].outcome is WARN
    assert small["memory"].detail == "8.0 GiB; the blueprint's minimum is 16 GiB"
    assert small["free disk"].outcome is WARN
    large = doctor.machine(32 << 30, 100 << 30)
    assert {check.outcome for check in large} == {OK}
    assert by_name(doctor.machine(None, 100 << 30))["memory"].outcome is WARN


def stand_in(engine: Engine, report: object) -> doctor.Machine:
    return doctor.Machine(
        run=engine,
        canary=canary(report),
        memory_bytes=lambda: 8 << 30,
        free_disk_bytes=lambda: 60 << 30,
    )


def test_a_machine_with_warnings_only_has_not_failed() -> None:
    report = {**doctor.expected(), "python": "3.12.7"}
    found = doctor.diagnose(images=["a", "b"], on=stand_in(Engine(), report))
    assert [check.name for check in found.checks] == [
        "engine",
        "engine seccomp",
        "engine rootless",
        "seccomp profile",
        "boundary in a",
        "boundary in b",
        "memory",
        "free disk",
    ]
    assert not found.failed
    assert doctor.render(found)[-1].endswith(": 0 failed, 2 warned")


def test_when_the_engine_does_not_answer_no_canary_runs() -> None:
    def never(image: str) -> bytes:
        raise AssertionError("the canary ran")

    machine = doctor.Machine(
        run=Engine(version=(doctor.TIMED_OUT, "")),
        canary=never,
        memory_bytes=lambda: 16 << 30,
        free_disk_bytes=lambda: 60 << 30,
    )
    found = doctor.diagnose(images=["a"], on=machine)
    assert found.failed
    assert by_name(found.checks)["boundary in a"].detail == "not run: the engine did not answer"


def test_the_rendered_lines_are_aligned_and_end_with_the_counts() -> None:
    found = doctor.diagnose(on=stand_in(Engine(options=(0, '["name=cgroupns"]')), {}))
    lines = doctor.render(found)
    assert lines[0] == "ok    engine           server 29.8.2"
    assert lines[1].startswith("fail  engine seccomp   ")
    assert lines[-1] == f"ow {found.version}: 1 failed, 2 warned"


def test_ow_doctor_fails_when_the_engine_cannot_be_started(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "doctor.json"
    argv = ["doctor", "--docker", str(tmp_path / "no-docker"), "--image", "img", "--json", str(out)]
    assert main(argv) == 1
    found = doctor.Diagnosis.model_validate_json(out.read_text(encoding="utf-8"))
    assert by_name(found.checks)["engine"].outcome is FAIL
    assert by_name(found.checks)["boundary in img"].outcome is FAIL
    assert "fail  engine" in capsys.readouterr().out
