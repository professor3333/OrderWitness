"""The inventory is read from inside a real guest image, under the replay boundary."""

import re
from pathlib import Path

import pytest

from orderwitness.inventory.reading import read_image
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError

pytestmark = pytest.mark.container

LOCK = Path(__file__).resolve().parents[2] / "guests" / "py312-pytest9.2.txt"


def pypi_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def test_the_reading_holds_every_locked_package_and_the_operating_system(guest_image: str) -> None:
    reading = read_image(ContainerRunner(image=guest_image))
    pinned = dict(re.findall(r"^([A-Za-z0-9._-]+)==(\S+)", LOCK.read_text(), flags=re.MULTILINE))
    installed = {pypi_name(d.name): d.version for d in reading.distributions}
    locked = {pypi_name(name): version for name, version in pinned.items()}
    assert locked.items() <= installed.items()
    assert "pip" in installed
    assert reading.python.startswith("3.12.")
    assert reading.os.id == "debian"
    assert {"base-files", "libc6"} <= {package.name for package in reading.debian}


def test_a_script_can_write_only_its_one_output_file(guest_image: str) -> None:
    script = b"open('/ow/out/other.json', 'w').write('x')\n"
    with pytest.raises(ContainerRunnerError, match=r"(?s)exited with 1:.*PermissionError"):
        ContainerRunner(image=guest_image).run_script(script, timeout_s=60, max_bytes=100)
