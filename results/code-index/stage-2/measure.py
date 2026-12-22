"""Stage 2 of ADR 0029, as declared in results/code-index/DECLARED.md (pushed at 46b9abf).

Run from a clean worktree at the declared commit:

    uv run --frozen python -I MEASURE OUT_DIR REPO_ROOT

REPO_ROOT is the main checkout, for its workspaces/, plan and records. Writes units.json and
trees.json to OUT_DIR. Only identifiers are written: paths, qualnames, lines, kinds, edges,
digests and counts. Source text is read to find matches and never written.
"""

import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

from orderwitness.context.index import INDEX_VERSION, build_index
from orderwitness.context.writes import SourceReader, _helpers, _implicit_setup, _locate
from orderwitness.tools.actions import LocateKind
from orderwitness.tools.code import locate

UNITS = (
    (
        "chuda-verbose",
        "attr:chuda.utils:DEFAULT_LOGGER_CONFIG",
        "tests/test_app.py::test_verbose[argv0]",
    ),
    (
        "clashogram-lang",
        "env:LANG",
        "test_everything.py::MessageFactoryTestCase::test_format_time_fa",
    ),
    (
        "config-better-xdg-cache",
        "env:XDG_CACHE_HOME",
        "tests/test___init__.py::TestXDG::test_xdg_data",
    ),
    (
        "crom-auto-id",
        "attr:cromulent.model:factory.auto_id_type",
        "tests/test_model.py::TestAutoIdentifiers::test_bad_autoid",
    ),
    (
        "django-hug-camelcase",
        "attr:djhug.settings:Settings._Settings__shared_state",
        "tests/test_settings.py::test_camelcased_response_data_ok",
    ),
    ("engfmt-constants", "attr:engfmt:Spacer", "test_text_processing.py::test_text_processing"),
    (
        "identixone-version",
        "env:IDENTIXONE_VERSION",
        "tests/api/test_api_client.py::TestAPIClient::test_version_get_from_environ",
    ),
    (
        "parse_it-envvar",
        "env:TEST_ENV",
        "test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case",
    ),
    (
        "policyuniverse-expand",
        "attr:policyuniverse.tests.test_expander_minimizer:EXPANDED_POLICY_1",
        "policyuniverse/tests/test_expander_minimizer.py::TestMethods::test_expand_minimize_over_policies_1",
    ),
    (
        "pyMeterBus-debug",
        "attr:meterbus.globals:g.debug",
        "tests/test_globals.py::TestSequenceFunctions::test_debug_set_true",
    ),
    (
        "terrascan-failures",
        "attr:terrascan.terrascan:jsonOutput",
        "tests/test_terrascan.py::test_fail",
    ),
)
TOP = 5


def query_of(handle: str) -> str:
    kind, _, rest = handle.partition(":")
    return rest if kind == "env" else rest.split(":", 1)[1]


def read_set(root, polluter):
    """What the static reading reads for the polluter: (role, path, name, def line, end line)."""
    path, *names = polluter.split("::")
    names[-1] = names[-1].split("[", 1)[0]
    module = SourceReader(root)._module(path)
    if isinstance(module, str):
        raise SystemExit(f"{polluter}: {module}")
    located = _locate(module, names)
    if located is None:
        raise SystemExit(f"{polluter}: not found")
    function, owner = located
    found = [("test", function)]
    found += [("setup", f) for _, f in _implicit_setup(module, owner)]
    found += [("helper", f) for _, f in _helpers(module, function, owner)]
    return [(role, path, f.name, f.lineno, f.end_lineno) for role, f in found]


def is_hit(definition, reads):
    return any(
        definition.path == path
        and definition.qualname.rsplit(".", 1)[-1] == name
        and definition.start_line <= line <= definition.end_line
        and definition.end_line == end
        for _, path, name, line, end in reads
    )


def text_matches(root, index, query):
    wanted = query.lower()
    lines = {}
    found = []
    for definition in sorted(index.definitions, key=lambda d: (d.path, d.start_line)):
        if definition.path not in lines:
            lines[definition.path] = (
                (root / definition.path).read_text(errors="replace").splitlines()
            )
        span = lines[definition.path][definition.start_line - 1 : definition.end_line]
        if any(wanted in line.lower() for line in span):
            found.append(definition)
    return found


def shown(definition, reads, edge=None):
    entry = {
        "path": definition.path,
        "qualname": definition.qualname,
        "kind": str(definition.kind),
        "lines": [definition.start_line, definition.end_line],
    }
    if edge is not None:
        entry["edge"] = edge
    entry["hit"] = is_hit(definition, reads)
    return entry


def first_hit(entries):
    return next((n for n, entry in enumerate(entries, 1) if entry["hit"]), None)


def load():
    return subprocess.run(["/usr/bin/uptime"], capture_output=True, text=True).stdout.strip()


def main() -> None:
    out, repo = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=False)
    plan = [
        line.split()
        for line in (repo / "data/interim/plain-search/plan.txt").read_text().splitlines()
    ]
    workspace = {incident: recipe for arm, incident, recipe, _ in plan if arm == "fixed"}
    jobs = json.loads((repo / "results/job-loop-plain/jobs.json").read_text())["jobs"]
    recorded = {job["incident"]: job["source_tree"] for job in jobs if job["arm"] == "fixed"}
    if len(workspace) != 37 or set(workspace) != set(recorded):
        raise SystemExit(f"expected 37 incidents: {len(workspace)} planned, {len(recorded)} run")

    git = shutil.which("git") or "git"
    commit = subprocess.run(  # noqa: S603 - fixed git arguments
        [git, "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    load_before = load()

    indexes = {}
    trees = []
    for recipe in sorted(set(workspace.values())):
        root = repo / "workspaces" / recipe
        began = time.perf_counter()
        index = build_index(root)
        seconds = time.perf_counter() - began
        indexes[recipe] = index
        incidents = sorted(i for i, r in workspace.items() if r == recipe)
        trees.append(
            {
                "recipe": recipe,
                "incidents": incidents,
                "tree": index.tree,
                "same_tree_as_jobs": all(recorded[i] == index.tree for i in incidents),
                "build_seconds": round(seconds, 4),
                "files": len(index.files),
                "unsupported": [{"path": f.path, "note": f.note} for f in index.unsupported],
                "definitions": len(index.definitions),
                "by_kind": {
                    kind: sum(1 for d in index.definitions if str(d.kind) == kind)
                    for kind in ("test", "fixture", "setup", "class", "function")
                },
            }
        )

    units = []
    for incident, handle, polluter in UNITS:
        recipe = workspace[incident]
        root = repo / "workspaces" / recipe
        index = indexes[recipe]
        query = query_of(handle)
        reads = read_set(root, polluter)
        located = locate(index, query, LocateKind.WRITER)
        index_top = [shown(hit.definition, reads, hit.edge) for hit in located[:TOP]]
        texts = text_matches(root, index, query)
        text_top = [shown(d, reads) for d in texts[:TOP]]
        units.append(
            {
                "incident": incident,
                "handle": handle,
                "polluter": polluter,
                "query": query,
                "same_tree_as_job": recorded[incident] == index.tree,
                "read_by_the_static_reading": [
                    {"role": role, "path": path, "name": name, "lines": [line, end]}
                    for role, path, name, line, end in reads
                ],
                "index": {
                    "matches": len(located),
                    "all_hits_at": [
                        n for n, h in enumerate(located, 1) if is_hit(h.definition, reads)
                    ],
                    "top": index_top,
                    "first_hit": first_hit(index_top),
                },
                "text": {
                    "matches": len(texts),
                    "all_hits_at": [n for n, d in enumerate(texts, 1) if is_hit(d, reads)],
                    "top": text_top,
                    "first_hit": first_hit(text_top),
                },
            }
        )

    measured = [u for u in units if u["same_tree_as_job"]]
    summary = {
        "declared": "results/code-index/DECLARED.md at 46b9abf",
        "code_commit": commit,
        "index_version": INDEX_VERSION,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "started": started,
        "load_before": load_before,
        "load_after": load(),
        "units": len(units),
        "units_measured": len(measured),
        "left_out": [u["incident"] for u in units if not u["same_tree_as_job"]],
        "index_hits_at_5": sum(1 for u in measured if u["index"]["first_hit"] is not None),
        "text_hits_at_5": sum(1 for u in measured if u["text"]["first_hit"] is not None),
    }
    (out / "units.json").write_text(
        json.dumps({"summary": summary, "units": units}, indent=2) + "\n"
    )
    (out / "trees.json").write_text(json.dumps({"trees": trees}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


main()
