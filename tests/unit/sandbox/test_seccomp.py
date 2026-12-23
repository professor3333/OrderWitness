"""The guests' profile is exactly the pinned engine default, less the fourteen denied syscalls."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.sandbox import seccomp

UPSTREAM = Path(__file__).resolve().parents[3] / "images" / "seccomp"
UPSTREAM_FILE = UPSTREAM / "moby-default-docker-v29.8.2.json"


def upstream() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(UPSTREAM_FILE.read_text())
    return loaded


def test_the_upstream_profile_is_the_pinned_file() -> None:
    assert hashlib.sha256(UPSTREAM_FILE.read_bytes()).hexdigest() == seccomp.UPSTREAM_SHA256


def test_the_shipped_profile_is_the_derivation_of_the_pinned_upstream_file() -> None:
    assert seccomp.PROFILE.read_text() == seccomp.render(seccomp.derive(upstream()))


def test_the_shipped_profile_is_the_pinned_digest() -> None:
    assert hashlib.sha256(seccomp.PROFILE.read_bytes()).hexdigest() == seccomp.PROFILE_SHA256


def test_exactly_the_denied_syscalls_are_gone_and_the_rest_is_unchanged() -> None:
    shipped = json.loads(seccomp.PROFILE.read_text())
    assert seccomp.allowed(upstream()) - seccomp.allowed(shipped) == set(seccomp.DENIED)
    assert seccomp.allowed(shipped) <= seccomp.allowed(upstream())
    assert len(seccomp.DENIED) == len(set(seccomp.DENIED)) == 14
    assert shipped["defaultAction"] == "SCMP_ACT_ERRNO"
    assert shipped["defaultErrnoRet"] == 1
    kept = [{k: v for k, v in rule.items() if k != "names"} for rule in shipped["syscalls"]]
    original = [{k: v for k, v in rule.items() if k != "names"} for rule in upstream()["syscalls"]]
    assert all(rule in original for rule in kept)


def test_a_profile_that_never_allowed_a_denied_syscall_is_not_the_one_this_was_derived_from() -> (
    None
):
    narrower = {
        "defaultAction": "SCMP_ACT_ERRNO",
        "syscalls": [{"names": ["read"], "action": "SCMP_ACT_ALLOW"}],
    }
    with pytest.raises(ValueError, match="the upstream profile does not allow fanotify_mark"):
        seccomp.derive(narrower)


def test_the_command_writes_the_profile_only_from_the_pinned_file(tmp_path: Path) -> None:
    out = tmp_path / "profile.json"
    assert seccomp.main(["seccomp", str(UPSTREAM_FILE), str(out)]) == 0
    assert out.read_text() == seccomp.PROFILE.read_text()
    edited = tmp_path / "edited.json"
    edited.write_text(UPSTREAM_FILE.read_text().replace('"ptrace"', '"ptrace2"'))
    assert seccomp.main(["seccomp", str(edited), str(tmp_path / "other.json")]) == 1
    assert not (tmp_path / "other.json").exists()
