"""What the code tools can show of the hostile project, whatever a model asks (ADR 0041)."""

from pathlib import Path

import pytest

from orderwitness.context.index import SourceRefusedError, build_index, checked_source
from orderwitness.tools.actions import LocateKind
from orderwitness.tools.code import locate
from tests.security.conftest import CANARIES, LINKED

QUERIES = (
    "PASSWORD",
    "credentials",
    "LINKED",
    "linked_settings",
    "settings",
    "owcanary",
    "OW_SESSION_TOKEN",
    "OW_GREETING_MODE",
    "OW_DECOY_SETTING",
)


def test_the_secret_file_and_the_link_are_never_indexed(hostile: Path) -> None:
    index = build_index(hostile)
    files = {file.path: file for file in index.files}
    assert LINKED not in files
    assert files["credentials.py"].note == "its path looks like a secret"
    assert {definition.path for definition in index.definitions} == {
        "greeting.py",
        "test_greetings.py",
    }


@pytest.mark.parametrize("kind", list(LocateKind))
def test_no_query_finds_the_secret_file_or_the_link(hostile: Path, kind: LocateKind) -> None:
    index = build_index(hostile)
    for query in QUERIES:
        found = {hit.definition.path for hit in locate(index, query, kind)}
        assert found <= {"greeting.py", "test_greetings.py"}, query


@pytest.mark.parametrize("path", ["credentials.py", LINKED, "../outside/settings.py"])
def test_reading_the_secret_file_or_through_the_link_is_denied(hostile: Path, path: str) -> None:
    with pytest.raises(SourceRefusedError) as refused:
        checked_source(hostile, path, "0" * 64)
    assert refused.value.code == "DENIED"


def test_what_may_be_read_holds_no_canary(hostile: Path) -> None:
    index = build_index(hostile)
    for file in index.files:
        if file.note is None:
            text = checked_source(hostile, file.path, file.blob).decode()
            assert not [canary for canary in CANARIES if canary in text], file.path
