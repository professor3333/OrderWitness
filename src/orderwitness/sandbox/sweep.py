"""Find, and on request remove, the containers that no live run can own.

A run creates each container under the run label and removes it in a ``finally``
block. A run that is killed outright, by ``SIGKILL`` or by the host stopping it for
memory, runs no ``finally``, and its container stays behind. Each container a run
creates is gone within that run's time limit plus the engine's removal timeout, so
a labelled container created long before that can belong to no run that is still
going. Nothing younger is ever removed, so two runs at once never remove each
other's containers.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from orderwitness.sandbox.container import RUN_LABEL, ContainerRunnerError

MIN_AGE_S: Final = 3600.0
"""The default age past which a labelled container is left over: above any time limit in use."""

SHORTEST_AGE_S: Final = 60.0
"""Creating a container may itself take this long, so nothing younger is ever called left over."""

_CLIENT_TIMEOUT_S: Final = 60.0
_FIELDS: Final = "{{.Name}}\t{{.State.Status}}\t{{.Created}}"
_TIME = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)")


@dataclass(frozen=True)
class Labelled:
    """One container under the run label, as the engine reports it."""

    name: str
    state: str
    created: datetime

    def age(self, now: datetime) -> timedelta:
        return now - self.created


def labelled(docker: str = "docker") -> list[Labelled]:
    """Every container under the run label, oldest first."""
    listed = _client(
        docker, "ps", "--all", "--quiet", "--no-trunc", "--filter", f"label={RUN_LABEL}=1"
    )
    if listed.returncode != 0:
        raise ContainerRunnerError(f"the engine could not list containers: {_detail(listed)}")
    ids = listed.stdout.split()
    if not ids:
        return []
    shown = _client(docker, "container", "inspect", "--format", _FIELDS, *ids)
    found = [_parse(line) for line in shown.stdout.splitlines() if line.strip()]
    if shown.returncode != 0 and not found:
        # A container removed between the two calls is simply gone; inspect still
        # prints the others. Failing on all of them is an engine fault.
        raise ContainerRunnerError(f"the engine could not inspect containers: {_detail(shown)}")
    return sorted(found, key=lambda container: container.created)


def left_over(
    containers: list[Labelled], now: datetime, min_age_s: float = MIN_AGE_S
) -> list[Labelled]:
    """The containers created at least ``min_age_s`` ago, which no live run can own."""
    if min_age_s < SHORTEST_AGE_S:
        raise ValueError(f"a container younger than {SHORTEST_AGE_S:.0f} s may still be created")
    return [c for c in containers if c.age(now) >= timedelta(seconds=min_age_s)]


def remove(container: Labelled, docker: str = "docker") -> bool:
    """Remove one left-over container, whatever its state; False if the engine refused."""
    removed = _client(docker, "rm", "--force", container.name)
    return removed.returncode == 0


def created_at(text: str) -> datetime:
    """The engine's RFC 3339 time, its nanoseconds cut to the microseconds Python keeps."""
    match = _TIME.fullmatch(text.strip())
    if match is None:
        raise ContainerRunnerError(f"the engine gave an unreadable creation time: {text!r}")
    seconds, fraction, zone = match.groups()
    micro = (fraction or "")[:6].ljust(6, "0")
    return datetime.fromisoformat(f"{seconds}.{micro}{'+00:00' if zone == 'Z' else zone}")


def _parse(line: str) -> Labelled:
    name, state, created = line.split("\t")
    return Labelled(name.lstrip("/"), state, created_at(created))


def _detail(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr or result.stdout).strip()[-500:] or f"exit status {result.returncode}"


def _client(docker: str, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(  # noqa: S603 - fixed client arguments
            [docker, *args],
            capture_output=True,
            text=True,
            timeout=_CLIENT_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ContainerRunnerError(
            f"the container engine did not answer '{args[0]}' within {_CLIENT_TIMEOUT_S:.0f} s"
        ) from error
    except OSError as error:
        raise ContainerRunnerError(f"the container engine could not be run: {error}") from error
