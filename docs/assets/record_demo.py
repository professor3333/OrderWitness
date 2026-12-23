"""Run the README's demo for real and record what each command printed, and how long it took.

usage: uv run python docs/assets/record_demo.py OUT_DIR

It needs parse_it's source in workspaces/parse_it and the image built from its recipe
(recipes/parse_it). The commands run inside OUT_DIR with relative paths, so the recording holds
no path of this machine. The verifier's key is a throwaway one made for the run.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "orderwitness-guest:parse_it-886d7de"
STEPS = [
    ["ow-verifier", "init", "--key-dir", "keys"],
    ["ow", "investigate", "--project", "project", "--container", IMAGE, "--incident",
     "incident.json", "--ledger", "ledger.db", "--candidate", "candidate.json"],
    ["ow-verifier", "verify", "--key-dir", "keys", "--candidate", "candidate.json", "--project",
     "project", "--out", "verdict.json"],
    ["ow", "export", "--verdict", "verdict.json", "--public-key", "keys/verifier.pub", "--out",
     "bundle"],
    ["ow", "replay", "bundle/manifest.json", "--project", "project", "--public-key",
     "keys/verifier.pub"],
    ["ow", "investigate", "--replay", "--project", "project", "--container", IMAGE, "--incident",
     "incident.json", "--ledger", "ledger.db"],
]  # fmt: skip


def main(argv: list[str]) -> int:
    out = Path(argv[1]).resolve()
    out.mkdir(parents=True)
    (out / "project").symlink_to(ROOT / "workspaces" / "parse_it")
    shutil.copy(ROOT / "benchmark" / "public" / "parse_it-envvar.json", out / "incident.json")
    environment = dict(os.environ, PYTHONUNBUFFERED="1")
    cast = []
    for step in STEPS:
        start = time.monotonic()
        process = subprocess.Popen(  # noqa: S603 - our own commands, fixed above
            ["uv", "run", "--no-sync", "--project", str(ROOT), *step],  # noqa: S607
            cwd=out,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        stdout = process.stdout
        if stdout is None:
            return 2
        lines = [[round(time.monotonic() - start, 3), line.rstrip("\n")] for line in stdout]
        status = process.wait()
        seconds = round(time.monotonic() - start, 3)
        cast.append({"command": " ".join(step), "exit": status, "seconds": seconds, "lines": lines})
        print(f"{' '.join(step[:2])}: exit {status}, {seconds} s")
        if status != 0:
            return 1
    (out / "cast.json").write_text(json.dumps(cast, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
