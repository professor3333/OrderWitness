"""List what is installed in a guest image, from inside it, with the standard library only.

Usage: ``python -I ow_inventory.py OUTPUT [DPKG_STATUS] [OS_RELEASE] [PATH ...]``

It runs under the image's own interpreter, which may be as old as Python 3.6, so it uses
nothing newer. It reads metadata files and never imports an installed distribution.
"""

import json
import os
import platform
import sys
from typing import Dict, Iterable, List

DPKG_STATUS = "/var/lib/dpkg/status"
OS_RELEASE = "/etc/os-release"
MAX_FILE_BYTES = 1024 * 1024
"""A metadata file larger than this is not read; its headers would come first anyway."""


def _read(path: str) -> str:
    with open(path, "rb") as handle:
        return handle.read(MAX_FILE_BYTES).decode("utf-8", "replace")


def _headers(text: str) -> Dict[str, str]:
    """The first value of each header in an email-style metadata block."""
    found = {}  # type: Dict[str, str]
    for line in text.splitlines():
        if not line.strip():
            break
        if line[:1] in (" ", "\t") or ":" not in line:
            continue
        name, _, value = line.partition(":")
        found.setdefault(name.strip().lower(), value.strip())
    return found


def _metadata_file(entry: str, name: str) -> str:
    path = os.path.join(entry, name)
    if name.endswith(".dist-info"):
        return os.path.join(path, "METADATA")
    if os.path.isdir(path):
        return os.path.join(path, "PKG-INFO")
    return path


def distributions(paths: Iterable[str]) -> List[Dict[str, str]]:
    """Each distribution found on ``paths``, once, as the first directory that holds it."""
    found = {}  # type: Dict[str, Dict[str, str]]
    for entry in paths:
        if not os.path.isdir(entry):
            continue
        for name in sorted(os.listdir(entry)):
            if not (name.endswith(".dist-info") or name.endswith(".egg-info")):
                continue
            path = _metadata_file(entry, name)
            if not os.path.isfile(path):
                continue
            headers = _headers(_read(path))
            if "name" not in headers or "version" not in headers:
                continue
            key = headers["name"].lower().replace("_", "-").replace(".", "-")
            found.setdefault(key, {"name": headers["name"], "version": headers["version"]})
    return [found[key] for key in sorted(found)]


def debian_packages(path: str) -> List[Dict[str, str]]:
    """Each package dpkg lists as installed, with its version, architecture and source."""
    if not os.path.isfile(path):
        return []
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8", "replace")
    packages = []  # type: List[Dict[str, str]]
    for block in text.split("\n\n"):
        headers = _headers(block.strip("\n"))
        if headers.get("status", "").split()[-1:] != ["installed"] or "package" not in headers:
            continue
        source, _, version = headers.get("source", headers["package"]).partition(" ")
        packages.append(
            {
                "name": headers["package"],
                "version": headers.get("version", ""),
                "architecture": headers.get("architecture", ""),
                "source": source,
                "source_version": version.strip("()") or headers.get("version", ""),
            }
        )
    return sorted(packages, key=lambda package: (package["name"], package["architecture"]))


def operating_system(path: str) -> Dict[str, str]:
    found = {}  # type: Dict[str, str]
    if os.path.isfile(path):
        for line in _read(path).splitlines():
            name, _, value = line.partition("=")
            found[name.strip()] = value.strip().strip('"')
    return {"id": found.get("ID", ""), "version_id": found.get("VERSION_ID", "")}


def main(argv: List[str]) -> int:
    output = argv[1]
    dpkg_status = argv[2] if len(argv) > 2 else DPKG_STATUS
    os_release = argv[3] if len(argv) > 3 else OS_RELEASE
    paths = argv[4:] if len(argv) > 4 else [entry for entry in sys.path if entry]
    reading = {
        "inventory_version": 1,
        "python": "{}.{}.{}".format(*sys.version_info[:3]),
        "machine": platform.machine(),
        "os": operating_system(os_release),
        "distributions": distributions(paths),
        "debian": debian_packages(dpkg_status),
    }
    with open(output, "w") as handle:
        json.dump(reading, handle, sort_keys=True)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
