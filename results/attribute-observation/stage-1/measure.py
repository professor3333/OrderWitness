"""Stage 1 of ADR 0020: observing must not change a pair's outcome, and must fit the replay limit.

For each of the 32 development incidents, replay its witnessed pair (polluter, victim) in the
image its published job used, three times plainly and three times observed, interleaved, and
write one JSON line per replay.

    uv run python measure.py REPO OUT.jsonl
"""

import json
import sys
from pathlib import Path

from orderwitness.models import IncidentManifest
from orderwitness.models.incident import Workspace
from orderwitness.probe.classify import classify
from orderwitness.sandbox import ContainerRunner

REPO = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2])
GROUPS = (
    ("results/job-loop-policy3", "development"),
    ("results/job-loop-heldout", "seen in policy 3's held-out run"),
)
BLOCKS = 3

with OUT.open("a", encoding="utf-8") as out:
    for results, group in GROUPS:
        jobs = json.loads((REPO / results / "jobs.json").read_text())["jobs"]
        for job in sorted((j for j in jobs if j["arm"] == "fixed"), key=lambda j: j["incident"]):
            incident = job["incident"]
            result = json.loads((REPO / results / "fixed" / f"{incident}.json").read_text())
            submission = result["submission"]
            manifest = IncidentManifest.model_validate_json(
                (REPO / "benchmark" / "public" / f"{incident}.json").read_bytes()
            )
            project = REPO / "workspaces" / manifest.repository.rstrip("/").split("/")[-1]
            runner = ContainerRunner(
                image=job["image"],
                hash_seed=manifest.runner.hash_seed,
                disabled_plugins=tuple(manifest.runner.disabled_plugins),
                project_environment=dict(manifest.runner.environment),
                scratch_copy=manifest.runner.workspace is Workspace.SCRATCH_COPY,
            )
            polluter, victim = submission["polluter"], submission["victim"]
            for block in range(BLOCKS):
                arms = ("plain", "observed") if block % 2 == 0 else ("observed", "plain")
                for arm in arms:
                    receipt = runner.run(
                        project, [polluter, victim], observe=victim if arm == "observed" else None
                    )
                    seen = classify(receipt, victim, manifest.signature)
                    observation = receipt.observation
                    record = {
                        "incident": incident,
                        "group": group,
                        "block": block,
                        "arm": arm,
                        "result": str(seen.result),
                        "reason": None if seen.reason is None else str(seen.reason),
                        "wall_ms": receipt.wall_ms,
                        "timed_out": receipt.timed_out,
                        "image": receipt.image,
                        "observation": None
                        if observation is None
                        else observation.model_dump(mode="json", exclude={"event", "seq"}),
                    }
                    out.write(json.dumps(record, sort_keys=True) + "\n")
                    out.flush()
                    print(incident, block, arm, record["result"], receipt.wall_ms, flush=True)
