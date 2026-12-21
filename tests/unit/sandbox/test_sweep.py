"""A sweep names only labelled containers too old for any live run, and removes them on request."""

import subprocess
from datetime import UTC, datetime, timedelta, timezone

import pytest

from orderwitness.cli import main
from orderwitness.sandbox import ContainerRunnerError
from orderwitness.sandbox.container import RUN_LABEL
from orderwitness.sandbox.sweep import Labelled, created_at, labelled, left_over

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)


def stamp(age: timedelta) -> str:
    """A creation time as the engine prints it, with nanoseconds."""
    return (datetime.now(UTC) - age).strftime("%Y-%m-%dT%H:%M:%S.%f") + "123Z"


class Engine:
    """A fake engine holding labelled containers: id -> (name, state, created)."""

    def __init__(self, containers: dict[str, tuple[str, str, str]], *, refuses_rm: bool = False):
        self.containers = containers
        self.refuses_rm = refuses_rm
        self.calls: list[tuple[str, ...]] = []

    def run(self, argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        args = tuple(argv[1:])
        self.calls.append(args)
        if args[0] == "ps":
            assert f"label={RUN_LABEL}=1" in args
            return self._done(args, 0, "".join(f"{i}\n" for i in self.containers))
        if args[:2] == ("container", "inspect"):
            ids = args[4:]
            lines = [
                "/{}\t{}\t{}\n".format(*self.containers[i]) for i in ids if i in self.containers
            ]
            missing = [i for i in ids if i not in self.containers]
            return self._done(args, 1 if missing else 0, "".join(lines), "No such container")
        if args[0] == "rm":
            if self.refuses_rm:
                return self._done(args, 1, err="removal of container is already in progress")
            name = args[-1]
            self.containers = {i: c for i, c in self.containers.items() if c[0] != name}
            return self._done(args, 0, name)
        raise AssertionError(f"unexpected engine call: {args}")

    @property
    def removed(self) -> list[str]:
        return [args[-1] for args in self.calls if args[0] == "rm"]

    @staticmethod
    def _done(
        args: tuple[str, ...], code: int, out: str = "", err: str = ""
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(["docker", *args], code, out, err)


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Engine:
    fake = Engine(
        {
            "a" * 64: ("ow-run-old", "created", stamp(timedelta(hours=20))),
            "b" * 64: ("ow-run-young", "running", stamp(timedelta(minutes=2))),
            "c" * 64: ("ow-run-exited", "exited", stamp(timedelta(hours=2))),
        }
    )
    monkeypatch.setattr(subprocess, "run", fake.run)
    return fake


def test_engine_times_are_read_to_the_microsecond_in_any_zone() -> None:
    assert created_at("2026-12-21T09:53:09.123456789Z") == datetime(
        2026, 12, 21, 9, 53, 9, 123456, tzinfo=UTC
    )
    assert created_at("2026-12-21T15:38:09+05:45") == datetime(
        2026, 12, 21, 15, 38, 9, tzinfo=timezone(timedelta(hours=5, minutes=45))
    )
    assert created_at("2026-12-21T09:53:09.5Z").microsecond == 500000


def test_an_unreadable_time_is_an_engine_fault() -> None:
    with pytest.raises(ContainerRunnerError, match="unreadable creation time"):
        created_at("21 Dec 2026")


def test_labelled_containers_are_listed_oldest_first_by_name(engine: Engine) -> None:
    found = labelled()
    assert [c.name for c in found] == ["ow-run-old", "ow-run-exited", "ow-run-young"]
    assert [c.state for c in found] == ["created", "exited", "running"]


def test_no_labelled_container_needs_no_inspection(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Engine({})
    monkeypatch.setattr(subprocess, "run", fake.run)
    assert labelled() == []
    assert [args[0] for args in fake.calls] == ["ps"]


def test_a_container_removed_between_listing_and_inspection_is_simply_gone(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        result = engine.run(argv, **kwargs)
        if argv[1] == "ps":
            engine.containers.pop("b" * 64)
        return result

    monkeypatch.setattr(subprocess, "run", run)
    assert [c.name for c in labelled()] == ["ow-run-old", "ow-run-exited"]


def test_an_engine_that_cannot_list_is_infrastructure(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1, "", "Cannot connect to the Docker daemon")

    monkeypatch.setattr(subprocess, "run", refuse)
    with pytest.raises(ContainerRunnerError, match="Cannot connect"):
        labelled()


def test_an_engine_that_does_not_answer_is_infrastructure(monkeypatch: pytest.MonkeyPatch) -> None:
    def hang(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(argv, 60)

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(ContainerRunnerError, match="did not answer 'ps'"):
        labelled()


def test_only_containers_past_the_age_are_left_over() -> None:
    containers = [
        Labelled("ow-run-a", "created", NOW - timedelta(seconds=3600)),
        Labelled("ow-run-b", "running", NOW - timedelta(seconds=3599)),
    ]
    assert [c.name for c in left_over(containers, NOW)] == ["ow-run-a"]
    assert [c.name for c in left_over(containers, NOW, 600)] == ["ow-run-a", "ow-run-b"]


def test_a_container_that_may_still_be_created_is_never_left_over() -> None:
    with pytest.raises(ValueError, match="may still be created"):
        left_over([], NOW, 59)


def test_the_sweep_lists_without_removing(
    engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sweep"]) == 1
    out = capsys.readouterr().out
    assert "2 labelled containers left over (1 younger one left alone" in out
    assert "ow-run-old  created  20.0 h old" in out
    assert "ow-run-exited  exited  2.0 h old" in out
    assert "ow-run-young" not in out
    assert "ow sweep --remove" in out
    assert engine.removed == []


def test_the_sweep_removes_only_left_over_containers(
    engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sweep", "--remove"]) == 0
    assert engine.removed == ["ow-run-old", "ow-run-exited"]
    assert [c[0] for c in engine.containers.values()] == ["ow-run-young"]
    assert capsys.readouterr().out.count("  removed") == 2


def test_a_refused_removal_is_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Engine({"a" * 64: ("ow-run-old", "dead", stamp(timedelta(days=3)))}, refuses_rm=True)
    monkeypatch.setattr(subprocess, "run", fake.run)
    assert main(["sweep", "--remove"]) == 1
    assert "ow-run-old  dead  3.0 days old  NOT removed" in capsys.readouterr().out


def test_nothing_left_over_is_a_clean_exit(
    engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sweep", "--older-than", "86400"]) == 0
    assert capsys.readouterr().out.strip() == (
        "no labelled container was created 86400 s ago or more "
        "(3 younger ones left alone: a run may still own them)"
    )


def test_an_age_a_live_run_could_reach_is_refused(
    engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sweep", "--older-than", "30", "--remove"]) == 2
    assert "at least 60 seconds" in capsys.readouterr().err
    assert engine.calls == []


def test_an_engine_failure_ends_the_sweep_as_infrastructure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def hang(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(argv, 60)

    monkeypatch.setattr(subprocess, "run", hang)
    assert main(["sweep"]) == 3
    assert "replay infrastructure failed" in capsys.readouterr().err
