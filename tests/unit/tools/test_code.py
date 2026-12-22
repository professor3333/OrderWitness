"""``locate`` and ``read`` over a job's code index: matched, never run; shown, never stale."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from orderwitness.context.index import build_index
from orderwitness.ledger.budget import DEFAULT_BUDGET, Charge
from orderwitness.ledger.reads import MeteredReads
from orderwitness.ledger.records import AttemptKind, Lease, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.tools.code import CodeTools, handle_name
from orderwitness.tools.handles import HandleTable, Span
from orderwitness.tools.registry import MAX_OUTPUT_BYTES, Registry, ToolResult
from tests.unit.context.test_index import project
from tests.unit.ledger.helpers import FakeClock, admission

TTL = 600_000

NODES = (
    "tests/test_app.py::TestApp::test_reader",
    "tests/test_app.py::test_settings[1]",
    "tests/test_app.py::TestApp::test_writer",
    "tests/test_app.py::test_settings[2]",
)


class Job:
    """One job's code tools, registry and handles over a synthetic project."""

    def __init__(self, ledger: Ledger, run_id: str, lease: Lease | None, root: Path) -> None:
        self.root = root
        self.reads = MeteredReads(ledger, run_id=run_id, lease=lease, ttl_ms=TTL)
        self.registry = Registry()
        self.tools = CodeTools(build_index(root), root, self.reads)
        self.tools.register(self.registry)
        self.handles = HandleTable("job-1")
        for nodeid in NODES:
            self.handles.test(nodeid)

    def locate(self, query: str, kind: str, limit: int = 5) -> ToolResult:
        return self._ask("locate", {"query": query, "kind": kind, "limit": limit})

    def read(self, span: str, offset: int = 0, lines: int = 100) -> ToolResult:
        return self._ask("read", {"span_id": span, "offset": offset, "lines": lines})

    def _ask(self, action: str, args: dict[str, Any]) -> ToolResult:
        return self.registry.handle(json.dumps({"action": action, "args": args}), self.handles)


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        yield opened


@pytest.fixture
def lease(ledger: Ledger) -> Lease:
    run = ledger.admit(admission(budget=DEFAULT_BUDGET))
    claimed = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(claimed, RunPhase.PREPARING)
    ledger.advance(claimed, RunPhase.EXPLORING)
    return claimed


@pytest.fixture
def job(ledger: Ledger, lease: Lease, tmp_path: Path) -> Job:
    return Job(ledger, lease.run_id, lease, project(tmp_path / "project"))


def shown(result: ToolResult) -> Any:
    assert result.ok, result.message
    return json.loads(result.output)


def test_locate_ranks_a_literal_writer_before_a_definition_that_only_mentions_the_key(
    job: Job, ledger: Ledger, lease: Lease
) -> None:
    answer = shown(job.locate("APP_HOME", "writer"))
    assert answer == {
        "results": [
            {
                "span": "S1",
                "path": "tests/test_app.py",
                "qualname": "TestApp.test_writer",
                "kind": "test",
                "lines": [10, 11],
                "edge": "writes env APP_HOME",
                "tests": [2],
            },
            {
                "span": "S2",
                "path": "tests/test_app.py",
                "qualname": "TestApp.test_reader",
                "kind": "test",
                "lines": [13, 14],
                "edge": "mentions APP_HOME",
                "tests": [0],
            },
        ],
        "truncated": False,
    }
    assert [a.kind for a in ledger.attempts(lease.run_id)] == [AttemptKind.READ]
    assert ledger.run(lease.run_id).spent == Charge.read()


def test_locate_finds_readers_attribute_writers_and_tests_by_name(job: Job) -> None:
    readers = shown(job.locate("app_home", "reader"))["results"]
    assert [(r["qualname"], r["edge"]) for r in readers] == [("read_home", "reads env APP_HOME")]
    writers = shown(job.locate("pkg.SETTING", "writer"))["results"]
    assert [(r["qualname"], r["edge"], r["tests"]) for r in writers] == [
        ("test_settings", "writes attribute pkg.SETTING", [1, 3])
    ]
    tests = shown(job.locate("test_writer", "test"))["results"]
    assert [(t["qualname"], t["edge"]) for t in tests] == [("TestApp.test_writer", "name")]
    fixtures = shown(job.locate("home", "fixture"))["results"]
    assert [f["qualname"] for f in fixtures] == ["home"]
    assert shown(job.locate("no_such_name", "symbol")) == {"results": [], "truncated": False}


def test_a_query_spelled_as_a_state_handle_matches_what_the_handle_names(job: Job) -> None:
    by_name = shown(job.locate("APP_HOME", "reader"))
    assert shown(job.locate("env:APP_HOME", "reader")) == by_name
    assert by_name["results"]
    writers = shown(job.locate("attr:pkg:SETTING", "writer"))["results"]
    assert [(w["qualname"], w["edge"]) for w in writers] == [
        ("test_settings", "writes attribute pkg.SETTING")
    ]


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("env:OW_KEY", "OW_KEY"),
        ("attr:app.config:Settings.mode", "Settings.mode"),
        ("OW_KEY", "OW_KEY"),
        ("env:", "env:"),
        ("attr:app.config", "attr:app.config"),
        ("attr::mode", "attr::mode"),
        ("tests/test_app.py::test_writer", "tests/test_app.py::test_writer"),
    ],
)
def test_only_a_whole_handle_spelling_is_read_as_one(query: str, name: str) -> None:
    assert handle_name(query) == name


def test_locate_issues_the_same_span_for_the_same_definition(job: Job) -> None:
    first = shown(job.locate("test_writer", "test"))["results"][0]["span"]
    again = shown(job.locate("APP_HOME", "writer"))["results"][0]["span"]
    assert first == again == "S1"


def test_locate_says_when_more_matched_than_it_shows(job: Job) -> None:
    answer = shown(job.locate("test", "symbol", limit=2))
    assert len(answer["results"]) == 2
    assert answer["truncated"] is True


@pytest.mark.parametrize("query", ["   ", "APP\x01HOME", "tab\there"])
def test_a_blank_or_control_character_query_is_refused_unpaid(
    job: Job,
    ledger: Ledger,
    lease: Lease,
    query: str,
) -> None:
    result = job.locate(query, "symbol")
    assert (result.dispatched, result.code) == (True, "BAD_QUERY")
    assert ledger.attempts(lease.run_id) == ()


def test_a_tree_with_nothing_indexed_has_no_index(
    ledger: Ledger,
    lease: Lease,
    tmp_path: Path,
) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "broken.py").write_text("def (:\n")
    result = Job(ledger, lease.run_id, lease, empty).locate("anything", "symbol")
    assert result.code == "NO_INDEX"
    assert ledger.attempts(lease.run_id) == ()


def test_read_shows_numbered_lines_of_an_issued_span(job: Job) -> None:
    span = shown(job.locate("test_writer", "test"))["results"][0]["span"]
    whole = shown(job.read(span))
    assert whole == {
        "span": "S1",
        "path": "tests/test_app.py",
        "qualname": "TestApp.test_writer",
        "blob": whole["blob"],
        "lines": [
            "10|     def test_writer(self):",
            '11|         os.environ["APP_HOME"] = "/srv/app"',
        ],
        "next_offset": None,
    }
    first = shown(job.read(span, offset=0, lines=1))
    assert (first["lines"], first["next_offset"]) == (["10|     def test_writer(self):"], 1)
    second = shown(job.read(span, offset=1, lines=1))
    assert (len(second["lines"]), second["next_offset"]) == (1, None)
    assert shown(job.read(span, offset=5))["lines"] == []


def test_a_span_whose_file_changed_is_stale_and_refused_unpaid(
    job: Job,
    ledger: Ledger,
    lease: Lease,
) -> None:
    span = shown(job.locate("test_writer", "test"))["results"][0]["span"]
    test_file = job.root / "tests" / "test_app.py"
    test_file.write_text(test_file.read_text() + "\n# changed\n")
    result = job.read(span)
    assert (result.code, result.message) == ("STALE", result.message)
    assert "has changed since it was indexed" in result.message
    assert len(ledger.attempts(lease.run_id)) == 1


def test_a_span_through_a_link_is_denied(job: Job) -> None:
    index = job.tools.index
    real = next(d for d in index.definitions if d.qualname == "read_home")
    linked = job.handles.span(
        Span(
            blob=real.blob,
            path="linked.py",
            qualname="read_home",
            start_line=real.start_line,
            end_line=real.end_line,
        )
    )
    result = job.read(linked)
    assert result.code == "DENIED"
    assert "goes through a link" in result.message


def test_an_unissued_span_is_refused_before_the_handler(job: Job) -> None:
    result = job.read("S9")
    assert (result.dispatched, result.code) == (False, "INVALID_REF")


def test_a_long_span_stops_before_the_output_cap_and_says_where_to_go_on(
    ledger: Ledger,
    lease: Lease,
    tmp_path: Path,
) -> None:
    root = tmp_path / "long"
    root.mkdir()
    body = "".join(f"    value_{n} = '{'x' * 100}'\n" for n in range(100))
    (root / "module.py").write_text(f"def long():\n{body}")
    job = Job(ledger, lease.run_id, lease, root)
    span = shown(job.locate("long", "symbol"))["results"][0]["span"]
    result = job.read(span)
    answer = shown(result)
    assert not result.truncated
    assert len(result.output.encode()) <= MAX_OUTPUT_BYTES
    assert 0 < len(answer["lines"]) < 100
    assert answer["next_offset"] == len(answer["lines"])
    rest = shown(job.read(span, offset=answer["next_offset"]))
    assert rest["lines"][0].startswith(f"{1 + answer['next_offset']}| ")


def test_a_replayed_job_answers_from_the_same_tree_without_paying(
    job: Job,
    ledger: Ledger,
    lease: Lease,
) -> None:
    located = job.locate("APP_HOME", "writer")
    read = job.read("S1")
    refused = job.locate(" ", "symbol")
    paid = ledger.attempts(lease.run_id)
    replay = Job(ledger, lease.run_id, None, job.root)
    assert replay.locate("APP_HOME", "writer").output == located.output
    assert replay.read("S1").output == read.output
    assert replay.locate(" ", "symbol").code == refused.code == "BAD_QUERY"
    assert ledger.attempts(lease.run_id) == paid
