"""`ow work`: a pass fetches, snapshots, then runs each admitted delivery's job."""

import argparse
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.controller.job import job_identity
from orderwitness.intake.admit import admit_delivery
from orderwitness.intake.github import GitHubApp, HttpResponse
from orderwitness.intake.worker import Stop, exclusive
from orderwitness.ledger.records import RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox import ContainerRunnerError
from tests.unit.intake.test_admit import ARCHIVE, IMAGE, profiles
from tests.unit.intake.test_fetch import SHA, GitHub
from tests.unit.intake.test_github import write_key
from tests.unit.intake.test_pull import DeliveryLog, Logged
from tests.unit.intake.test_snapshot import STORAGE as SOURCE_STORAGE
from tests.unit.intake.test_snapshot import SourceHost
from tests.unit.ledger.helpers import FakeClock, admission
from tests.unit.ledger.test_deliveries import FIRST, delivery


@dataclass
class Both:
    """GitHub as the worker sees it: run artifacts for a fetch, and archives for a snapshot."""

    runs: GitHub = field(default_factory=GitHub)
    source: SourceHost = field(default_factory=lambda: SourceHost(archive=ARCHIVE))

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        if url == SOURCE_STORAGE or "/tarball/" in url:
            return self.source(method, url, headers, body, limit)
        return self.runs(method, url, headers, body, limit)


@dataclass
class Engine:
    """The container engine, as far as the worker asks it: which image IDs it holds."""

    images: set[str] = field(default_factory=lambda: {IMAGE})
    down: bool = False

    def __call__(self, *, image: str, **_: Any) -> "Engine.Runner":
        return Engine.Runner(image if image in self.images else "sha256:" + "f" * 64, self.down)

    @dataclass
    class Runner:
        found: str
        down: bool

        def image_id(self) -> str:
            if self.down:
                raise ContainerRunnerError("the engine did not answer")
            return self.found


@dataclass
class Jobs:
    """`ow investigate --delivery`, as the worker calls it: the deliveries given, and an answer."""

    status: int = 0
    given: list[str] = field(default_factory=list)
    traces: list[Path | None] = field(default_factory=list)

    def __call__(self, args: argparse.Namespace) -> int:
        self.given.append(args.delivery)
        self.traces.append(args.trace)
        print(f"job for delivery {args.delivery}")
        return self.status


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> Both:
    stand_in = Both()
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=stand_in))
    return stand_in


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Engine:
    stand_in = Engine()
    monkeypatch.setattr(cli, "ContainerRunner", stand_in)
    return stand_in


@pytest.fixture
def jobs(monkeypatch: pytest.MonkeyPatch) -> Jobs:
    stand_in = Jobs()
    monkeypatch.setattr(cli, "_run_investigate", stand_in)
    return stand_in


@pytest.fixture
def argv(tmp_path: Path, key: rsa.RSAPrivateKey) -> list[str]:
    ledger = tmp_path / "ledger.db"
    with Ledger.open(ledger, clock=FakeClock()) as opened:
        opened.record_delivery(delivery(sha=SHA))
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(
        json.dumps(
            {"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]}
        )
    )
    approved = tmp_path / "profiles.json"
    approved.write_text(profiles().model_dump_json())
    return [
        "work",
        f"--ledger={ledger}",
        f"--allowlist={allowlist}",
        f"--profiles={approved}",
        "--app-client-id=Iv23liExample",
        f"--app-key={write_key(tmp_path / 'app.pem', key)}",
    ]


def test_a_pass_fetches_snapshots_and_runs_the_admitted_job(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    trace = tmp_path / "trace.jsonl"
    assert main([*argv, f"--trace={trace}"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"delivery {FIRST}: captured: ")
    assert any(line.startswith(f"commit {SHA[:12]} of repository 11: snapshotted") for line in out)
    assert out[-1] == f"job for delivery {FIRST}"
    assert (jobs.given, jobs.traces) == ([FIRST], [trace])
    asked = (len(github.runs.asked), len(github.source.asked))

    assert main(argv) == 0
    assert capsys.readouterr().out == f"job for delivery {FIRST}\n"
    assert jobs.given == [FIRST, FIRST]
    assert (len(github.runs.asked), len(github.source.asked)) == asked


def test_a_delivery_not_admitted_is_reported_and_kept_for_later(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    engine.images = set()
    assert main(argv) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[-1] == (
        f"delivery {FIRST}: not admitted yet: the approved image {IMAGE[:19]} is not on this"
        " machine"
    )
    assert jobs.given == []

    (tmp_path / "profiles.json").write_text(profiles(repository="owner/other").model_dump_json())
    assert main(argv) == 0
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith(f"delivery {FIRST}: not admitted yet: ")
    assert "owner/other" in line
    assert jobs.given == []


def test_an_outage_ends_the_pass_before_any_snapshot_or_job(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github.runs.answers["artifacts"] = HttpResponse(503, {}, b"")
    assert main(argv) == 3
    assert "GitHub is unavailable" in capsys.readouterr().out
    assert (github.source.asked, jobs.given) == ([], [])


def test_a_job_the_engine_cannot_run_ends_the_pass(
    argv: list[str], github: Both, engine: Engine, jobs: Jobs
) -> None:
    jobs.status = 3
    assert main(argv) == 3
    assert jobs.given == [FIRST]


def test_an_engine_that_does_not_answer_ends_the_pass_before_any_job(
    argv: list[str], github: Both, engine: Engine, jobs: Jobs, capsys: pytest.CaptureFixture[str]
) -> None:
    engine.down = True
    assert main(argv) == 3
    assert "ow work: the container engine failed: the engine did not answer" in (
        capsys.readouterr().err
    )
    assert jobs.given == []


def test_a_second_worker_on_the_same_ledger_is_refused(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    with exclusive(tmp_path / "ledger.db"):
        assert main(argv) == 2
    assert "another worker holds the ledger" in capsys.readouterr().err
    assert (github.runs.asked, jobs.given) == ([], [])


def test_too_short_a_wait_and_unreadable_input_are_refused(
    argv: list[str], capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main([*argv, "--every=9"]) == 2
    assert "--every must be at least 10 seconds" in capsys.readouterr().err
    (tmp_path / "profiles.json").write_text("{}")
    assert main(argv) == 2
    assert "profiles" in capsys.readouterr().err


def test_with_nothing_waiting_a_pass_says_so(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    empty = tmp_path / "empty.db"
    with Ledger.open(empty):
        pass
    assert main([*argv, f"--ledger={empty}"]) == 0
    assert capsys.readouterr().out == (
        "nothing to do: no delivery waits for a fetch, a snapshot or a job\n"
    )


class ThreePasses(Stop):
    """Stops the worker after its third pass instead of waiting between passes."""

    def __init__(self) -> None:
        super().__init__()
        self.waits: list[float] = []

    def wait(self, seconds: float) -> bool:
        self.waits.append(seconds)
        if len(self.waits) == 3:
            self.set()
        return bool(self)


@pytest.mark.parametrize("admitted", [True, False])
def test_repeated_passes_run_a_job_once_and_report_a_refusal_once(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    admitted: bool,
) -> None:
    stops: list[ThreePasses] = []

    def made() -> ThreePasses:
        stops.append(ThreePasses())
        return stops[-1]

    monkeypatch.setattr(cli, "Stop", made)
    if not admitted:
        engine.images = set()
    assert main([*argv, "--every=10"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("working on ")
    assert out[0].endswith(" every 10 s; stop with Ctrl-C or SIGTERM")
    assert out[-1] == "ow work: stopped"
    assert stops[0].waits == [10, 10, 10]
    assert jobs.given == ([FIRST] if admitted else [])
    refused = [line for line in out if "not admitted yet" in line]
    assert len(refused) == (0 if admitted else 1)


ENDED = (
    "1 delivery's job ended before this pass and is not run again;"
    " ow investigate --delivery ID --profiles PROFILES --replay shows one"
)


def left_at(ledger_path: Path, phase: RunPhase) -> None:
    """The run ow investigate --delivery admits for the first delivery, left at ``phase``."""
    with Ledger.open(ledger_path) as ledger:
        admitted = admit_delivery(ledger, ledger_path, FIRST, profiles())
        manifest = IncidentManifest.model_validate_json(admitted.incident.read_bytes())
        identity = job_identity(manifest, source_tree=admitted.tree_sha256, image=admitted.image)
        run = ledger.admit(
            admission(
                identity.job_key,
                task_hash=identity.task_hash,
                source_sha=admitted.tree_sha256,
                image=admitted.image,
                policy_hash=identity.policy_hash,
            )
        )
        lease = ledger.claim(run.run_id, "ow-investigate", ttl_ms=60_000)
        closed = phase is RunPhase.CLOSED
        path = [RunPhase.PREPARING, RunPhase.EXPLORING]
        if phase in (RunPhase.VERIFYING, RunPhase.INCONCLUSIVE):
            path.append(phase)
        elif closed:
            path.append(RunPhase.INCONCLUSIVE)
        for step in path:
            ledger.advance(lease, step)
        if closed:
            ledger.conclude(lease, Verdict.INCONCLUSIVE, reason="the references disagreed")
        assert ledger.run(run.run_id).phase is phase


@pytest.mark.parametrize(
    ("phase", "ended"),
    [
        (RunPhase.VERIFYING, True),
        (RunPhase.CLOSED, True),
        (RunPhase.EXPLORING, False),
        (RunPhase.INCONCLUSIVE, False),
    ],
)
def test_a_new_worker_skips_a_job_that_ended_and_resumes_one_cut_short(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    phase: RunPhase,
    ended: bool,
) -> None:
    assert main(argv) == 0
    capsys.readouterr()
    left_at(tmp_path / "ledger.db", phase)
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert out == (f"{ENDED}\n" if ended else f"job for delivery {FIRST}\n")
    assert jobs.given == ([FIRST] if ended else [FIRST, FIRST])


def test_a_worker_says_once_which_jobs_ended_before_it(
    argv: list[str],
    github: Both,
    engine: Engine,
    jobs: Jobs,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert main(argv) == 0
    left_at(tmp_path / "ledger.db", RunPhase.VERIFYING)
    capsys.readouterr()
    monkeypatch.setattr(cli, "Stop", ThreePasses)
    assert main([*argv, "--every=10"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1:] == [ENDED, "ow work: stopped"]
    assert jobs.given == [FIRST]


@dataclass
class WithLog:
    """GitHub with the App's delivery log beside what a fetch and a snapshot ask for."""

    log: DeliveryLog
    rest: Both = field(default_factory=Both)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        if "/app/hook/deliveries" in url:
            return self.log(method, url, headers, body, limit)
        return self.rest(method, url, headers, body, limit)


def pulling(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[WithLog, list[str]]:
    secret = tmp_path / "webhook-secret"
    secret.write_text("a webhook secret\n")
    secret.chmod(0o600)
    stored = Logged(1, FIRST, {}, b"{}", b"a webhook secret", installation=7)
    stand_in = WithLog(DeliveryLog([stored]))
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=stand_in))
    return stand_in, [f"--pull-secret-file={secret}"]


def test_a_pass_with_a_pull_secret_pulls_first_then_goes_on(
    argv: list[str],
    engine: Engine,
    jobs: Jobs,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github, pull = pulling(monkeypatch, tmp_path)
    assert main([*argv, *pull]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("pulled 0 new deliveries from 1 logged attempt; 1 skipped")
    assert out[1].startswith(f"delivery {FIRST}: captured: ")
    assert jobs.given == [FIRST]
    assert github.log.details() == []


def test_an_outage_while_pulling_ends_the_pass_before_any_fetch(
    argv: list[str],
    engine: Engine,
    jobs: Jobs,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github, pull = pulling(monkeypatch, tmp_path)
    github.log.outage_at = 0
    assert main([*argv, *pull]) == 3
    assert capsys.readouterr().out.startswith("ow pull: stopped, GitHub is unavailable: ")
    assert (github.rest.runs.asked, jobs.given) == ([], [])


def test_a_pull_secret_others_may_read_is_refused_before_any_pass(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    github, pull = pulling(monkeypatch, tmp_path)
    (tmp_path / "webhook-secret").chmod(0o644)
    assert main([*argv, *pull]) == 2
    assert github.log.paths == []
